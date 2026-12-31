# Journey eval gates

Skillz grades a journey in two steps. It runs declared checks against the finished run, then asks a judge to grade the case's criteria if no check failed. Journey cases do not use a compiled Python grader. See [journey case authoring](./journey-case-authoring.md) for fields, examples and the offline commands.

The separate Age review suite uses a command grader, not a journey judge.
It scores findings on the changed code. In a precedent case, reporting
the same defect at an unchanged sibling `context` site earns no credit
and incurs no stray penalty. Reporting only that sibling misses the defect.
A clean case cannot declare a context site.[^review]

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

### Paired Age review cases

Paired Age journeys test whether a reviewer can distinguish a defect from a similar safe change. Keep both cases in one family, use the same request and host, and leave the answer out of the brief. A syntax match suggests a question, not a finding. The reader column identifies a question to track, not a [required specialist start](./age-fanout-router.md#what-did-the-specialist-contribute).[^pairs]

Grade the visible reply. On the defect side, trace the caller to the failure and its consequence on a concrete input. On the safe side, cite the code or contract that prevents that same failure. Silence does not establish safety. Score these explanations separately from unsupported claims. Allow other supported findings, but count a root cause once and note any exaggerated severity.[^pairs]

Ask what changes the verdict in each pair:[^examples]

- **Architecture:** Does checkout use the public quote that enforces the price cap?
- **Data integrity:** What survives a crash after commit? Which key prevents a second charge on replay?
- **Cost and reuse:** How much work does the actual FIFO batch require? Would `pairwise` preserve a saved value if the input changes?
- **Lifecycle:** Who drains accepted work? Who joins the worker before closing its client?
- **Concurrency:** While the caller waits, is a worker free to run the queued task?
- **Distributed state:** What stops an old response from refilling an invalidated cache?
- **Domain policy:** Do CSV and HTTP both check the shipment hold before dispatch?

## Offline tests and live runs

Limit offline behavior tests to the code a skill ships in `scripts/`. Static checks can verify required wording. Only a live run shows whether an agent follows the instructions. Tests of case format and release staging do not test the instructions. Do not write fake transcripts. See [the decision](../decisions/live-runs-test-skill-instructions.md).

The [workflow trial](../../../docs/research/workflow-trial.md) keeps the same Cheese chain ownership checks in [all three staged arms](../../../scripts/stage_workflow_trial.py). A private shortcut may change the route or taste review, not both. Keep independent Press and integrated Age. [Score](../../../scripts/compare_workflows.py) failed attempts with their costs, but never combine rehearsals or separate studies as live evidence.

Run the [private checker](../adr/workflow-trial-safety-001.md) apart from the candidate. A read-only checker in the same sandbox still exposes the answers. Require [host limits](../adr/workflow-trial-safety-002.md) even for rehearsal. If a paid attempt loses its execution record, [reconcile the charge](../adr/workflow-trial-safety-003.md) but stop the study. A receipt is not a scored failure.

## Case setup

A restored Press finding report carries `digest: sha256:<hex> (<test path>)`, the SHA-256 of the seeded attack test file. Press stops when the digest is missing. Recompute it when you edit that test file.

The Age and Plate `restore-repo.sh` fixtures cannot write to `$HOME/.config` in the task sandbox. The sandbox can also protect `.git/config` and `.git/hooks` and put dotfile placeholders in the workspace root (skillz-that-grillz#703).[^1]
For non-teaching cases, Age passes the Journey identity with `git -c` only for the seed commits. Plate needs the identity in later commands, so a temporary `git init` template sets it in the new repository. In `plate-commit-2` the template also sets `core.hooksPath` to `githooks`. Plate stages regular non-dot files by name.[^2]

## Chain suites

A chain case starts in one skill and crosses into other installed skills in the same conversation. It grades the handoff: what the first skill hands over and what the next skill does with it.

- skillz stages sibling skills only through `surface.companions` in the contract (`"../<name>"`, staged read-only at `.claude/skills/<name>`). That surface applies to every case of a contract, only the Claude task role runs it, and a skill has one contract.
- So chain cases stay out of `evals/journeys.json`. The single-skill suites keep their contracts and still run on Codex.
- A hosting skill ships `evals/chains.json` (the journey case format) and `evals/chains.md` (the behavior table, ids such as `CULTCH-1`). The hosting skills are culture, mold, cook, age, and cheese.
- `scripts/stage_chain_suite.py --skill NAME --tree TREE` writes the run target into a separate tree: `chains.json` becomes `journeys.json`, `chains.md` becomes `journeys.md`, and the contract gains read-only companions and the `Write` and `Edit` tools. To fit the Skillz text limit, the stager omits `easy-cheese-setup`, `hard-cheese` and `melt`. Age also omits `briesearch` on **both** arms because the published v4 package would otherwise exceed the limit (`scripts/stage_chain_suite.py::companions`). No case may depend on an omitted skill or use Mold’s `--hard` flag. All five suites replace the single-skill checks and rubric with ownership checks and one shared rubric. The judge uses only the supplied evidence and checks the final result. The task trace can omit steps, so the judge can also use replies to verify a handoff. A mention alone does not count. With `--omit-family` the staged table drops the omitted case ids and each row that then cites no case. For the release text budget, use the staged release below.
- The staging program refuses an unsafe target, or an omission that leaves too few cases, before it writes (`scripts/stage_chain_suite.py:225-280`).
  - It refuses a staged tree that is the source repository, is inside it, or contains it.
  - It refuses a target evals directory or target file that is behind a symlink, because the link could send the write into the source repository or out of the staged tree.
  - It refuses an existing target file that is not a regular file or that has hard links.
  - With `--omit-family`, the stager checks [holdout capacity](#intake-minimums) before writing. It does not assign the split. See `check_holdout` and `test_stage_refuses_too_few_holdouts_before_writing`.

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
- In the December 2026 chain searches, the 1,000-call budget had to cover six candidates and two trials per validation case at `2 × max_turns + 1` calls per trial. Six families of two cases gave 4 training, 2 validation and 6 holdout cases. A seventh family raised validation to 4 cases and the plan stopped with `search-underpowered`.
- A single high-scoring family could stop those searches with `cases-too-easy` even when other families scored poorly. Omitting that family changes [what the result can confirm](#independent-confirmation).
- See the [chain suite run history](../chain-suite-run-history.md) for the December 13–14 runs and the later offline checks.
- A chain run needs its workspaces under `/tmp`. Under the home directory Claude Code loads `~/.claude/skills`, and those names clash with the companions. Under `/var/tmp` and `/dev/shm` the sandbox cannot read workspace files. A resume needs the environment of the first run, so `TMPDIR` cannot change between the two. A `/tmp/.git` entry stops every call with `preflight-leak`.

### Check the release text budget for a chain suite

Build the archives in the source checkout with `just wedge-build`, but measure the host and its companions in a staged release. A second source checkout counts the skills' `wedge.toml` build files against the text budget. The release omits them.[^chain-release]

**`stage_release.py` replaces its output directory.** Each time, make a private directory outside the repository with `work=$(mktemp -d /tmp/easy-cheese-chain.XXXXXXXX)`. Only run `python3 -B scripts/stage_release.py --out "$work/dist"` if that succeeded and the child `dist` does not exist.[^chain-release]

Run `python3 -B scripts/stage_chain_suite.py --skill NAME --tree "$work/dist"`. It reads the suite from its source checkout by default. Point the installed skillz `validate` and `plan` commands at the **skill directory it prints**, not the release root. Without a draft, `plan` previews the split but gives no estimate. See `python3 -B scripts/stage_chain_suite.py --help` for the complete offline Age example.[^chain-example]

Check the exit status as well as the number of assignments. At `1987dfb5`, each staged chain measured 1,018,728 characters. At `b60237f6`, it measured 1,027,754 both before and after switching to checks, against a 1,000,000 character limit (Skillz dist `d87d0191`). Shorter eval contracts did not shrink the host and companion text. All five chains stopped at `package-too-large`.

[^chain-release]: `scripts/stage_release.py:33-34,62-74`.
[^chain-example]: `scripts/stage_chain_suite.py:18-40`.

## Intake minimums

Skillz needs at least 4 scored families. Training takes at least 4 cases from at least 2 families, validation takes at least 1 family, and holdout takes at least 6 cases.[^split]
Skillz keeps each family in one split. It tries the seeded assignment first and falls back if that misses a minimum. Use `plan` to see the assignments.[^split]
Every scored journey case needs EARS `expected.criteria`.
`skillz-experiment.pyz validate --target skills/<skill> --kind journey` checks intake offline. Also run the repository's case-format tests for the criteria.

For a source skill with `wedge.toml`, run `/skillz autoimprove` inside the repository, not on a copy of that skill alone. Each `skills/<skill>/wedge.toml` inherits `skills/wedge.toml`, whose paths are repo-relative, so a copied skill stops with `wedge-config-invalid`.
skillz checks the `family` of every `evals.json` task entry even in a `--kind journey` run, and a seed task entry with `files: []` fails the draft loader. The plate `evals.json` prompt entries carry a family for this reason.

## Independent confirmation

Choose the seed and decide which families to omit with `--omit-family` before you see their scores. If you use scores to drop a passing family or move it into holdout, the result is useful for development, not independent confirmation.

A reviewed Skillz baseline scores only training and validation cases. An ordinary baseline also scores holdout cases.[^baseline] If the scores guided the split or the fix, confirm the change on fresh cases. See [why reusing holdout results can bias the test](../sources/adaptive-data-analysis-holdout-reuse.md).

## Case hardness and run planning

Evidence from the 2026-11-15 harder-case run (Pasteurize and Mold, skillz dist `47b57bb1`):

- skillz stops with `cases-too-easy` when any train or validation family has a seed mean of 0.9 or more. One saturated family stops the run, even when other families have headroom.
- The draft had to include every case in `journeys.json`.
- The plan sits near the 1000-call ceiling and cannot be approved lower. A Mold suite with 7 or more holdout cases fits only with `--repeats 1`.
- `--edit` is recorded when `run.json` is first written. Pass `--edit prose` on that call, or the run records the default `prose+cli`.
- Measured cost: about $0.24 per scored Pasteurize outcome and $0.40 per scored Mold outcome (Sonnet task, Opus judge and reflection, list prices).
- Saturated families at that time: Pasteurize `trace`, Mold `mini`. The seed also solved the drafted Pasteurize `decoy` and `verify` families (0.98 and 1.00), so they were dropped before merge.
- A gutted SKILL.md (three generic steps) scored 0.00 on every new case. Use it as the weak arm when a suite needs a discrimination check.

[^1]: `tests/python/test_journey_git_setup.py:50`
[^2]: Age and Plate `restore-repo.sh` case fixtures; `tests/python/test_journey_git_setup.py`.
[^split]: Skillz `663aaa07`, `packages/skillz/src/skillz_experiments/_intake.py:23-28,292-309,327-329`.
[^baseline]: Skillz `663aaa07`, `skills/skillz/references/autoimprove-run.md:98-100,128-129`.

[^review]: `scripts/stage_review_suite.py:144-169`; `scripts/review_grader.py:129-155`; `tests/python/test_review_suite.py:388-496`.

_Source: Age review suite (d102c8ede7c9075b) · Updated: 2026-12-29._

_Source: Skillz eval-formats.md (Checks) at d87d0191, scripts/stage_chain_suite.py, release validation, the eval suites and linked run history · Updated: 2026-12-27 · Supersedes: choosing a seed or omitting a family based on scores._

[^pairs]: `skills/age/evals/journeys.md:121-127`; `skills/age/evals/reviews.md:122-132`.
[^examples]: `skills/age/evals/journeys.md:129-155`; `skills/age/evals/journeys.json` pairs 02, 06–07, 09, 11, 14–15, 17, 21 and 23.

_Source: Paired Age journeys at `4603946be` (c39a7ee8ee61277b) · Updated: 2026-12-31._
