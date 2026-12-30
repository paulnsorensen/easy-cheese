# /cook — Auto mode chain mechanics

This file defines the default chain after Cook's own work. `--auto` names the same chain. `--safe` replaces it with the menu in `SKILL.md` § Handoff.

It defines the per-step chain, two-cure-pass cap enforcement, early-stop conditions, no-chain isolation for the fan pathway, and the final-report template.

## Cook entry preflight

The chain uses the same `cook(spec_ref, correction = false)` contract as a `--safe` run.

For behavior work, Cook writes tests against the spec's acceptance criteria where they fit.

For non-behavior work, Cook verifies the requested change through its own path.

Cook requires all tests and relevant gates to be GREEN before it runs the Press loop.

When `correction = true`, Cook limits the scope to the active Press finding or `coverage_gap`.

Cook cannot weaken or bypass existing tests.

## What auto mode does

1. After Cook completes the inner implementation and green gates, Cook runs its Press loop for behavior work.
   See [`press-loop.md`](press-loop.md).
   Only `green` continues the chain.
   Cook writes the package-ready report.
   Cook then invokes `/age <slug> --auto` with `handoff_context.source_skill: /cook` and `publisher: /cook`.
   Use Age's adaptive review and carry any review limit and observed spend into Age.
   Cook also forwards `--hard` when the user supplied it.
   Cook does not forward `--open-pr`, because Cook owns publication.

2. The chain is cook with its Press loop, then age, cure, age, and so on.
   Non-behavior work skips the Press loop.
   Cook halts on `halt: correction-cap`, `halt: coverage-gap`, and `halt: press-round-limit`.
   Press reports `blocked` for invalid evidence or a production change.

3. `/age <slug> --auto` writes the report.
   Only a nonempty eligible selection invokes `/cure <slug> --auto --stake medium+` (see `../../age/references/handoff-detail.md` § Dispatch).
   With no eligible ids, start no Cure, surface any holds, and continue at step 6.
   Every Age dispatch carries the pipeline slug, `--auto`, and any user-supplied `--hard`.
   Every Age and Cure dispatch also carries `publisher: /cook`.

4. `/cure --auto --stake medium+` bypasses the selection gate.
   It applies only the locked ids (see `../../cure/references/selection.md` § Auto-mode selection).
   It then invokes `/age <slug> --scope <touched-paths> --auto` for verification.
   The scoped call keeps the pipeline slug, because Age needs it for its lock and its report path.
   Never dispatch `/age --scope <touched-paths> --auto` without the slug.
   The call also forwards `--hard` when the user supplied it.

5. In the linear chain, the age → cure cycle has a maximum of **two cure passes total**.
   Each pass applies only eligible ids after expansion and lock. Never restore a held, skipped or deferred finding; stop on ambiguous carry.
   After pass 2, one final Age checks the result. Never run a third Cure, even if new findings remain.
   Then the chain ends with a final summary.

6. Cook owns the terminal `/plate` dispatch. Age and Cure return control to Cook.
   When the last Age returns `next: done`, run the write-back in [`post-pr-writeback.md`](../../cure/references/post-pr-writeback.md), then dispatch `/plate [--hard]` once.
   The user's request to build includes permission to open or update the pull request.
   Skip `/plate` when the user limited the run, such as "no publication".
   Do not dispatch `/plate` when findings remain or the chain stopped early.
   An unanswered hold counts as a remaining finding.
   A finding that the user explicitly deferred does not count as remaining. Name it in the pull request.
   `/plate` honors explicit topology.
   Otherwise it decides the shape without asking.
   The user reviews and merges the pull request.

## Cap enforcement

The chain length enforces the two-cure-pass cap. Age does not enforce the cap.

Age starts in a fresh context for each pass. Therefore, age cannot count prior passes.
Carry observed cumulative starts and remaining capacity to each pass and across resumes. A fresh context does not reset the budget. Pass unresolved holds through the latest Age report or pick; do not match by location alone.

Each Age pass takes the report's `next:` from `findings recommend`.
That value is informational for cap enforcement. It does not select fixes.

Before the cap, dispatch Cure for the eligible ids, even if a clear pick falls outside the recommendation.
With no eligible ids, start no Cure and surface any holds, even if the report says `next: cure`. Then follow step 6 above.

`/cook` does not pass a pass-ordinal hint to age.

Age does not need to know whether it performs the first or second post-cure check.

The orchestrator owns the pass position.

## When auto mode stops early

- A quality gate fails **new** or **changed** against baseline, as defined in [`quality-gates.md`](quality-gates.md).
  Auto mode stops when the two fix rounds end.
  Auto mode also stops when the no-progress check trips.
  Auto mode also stops when the quality-gate fix requires a design decision.
  Record Identical-to-baseline failures outside the cooked contract.
  These failures never stop auto mode.

- The Press loop halts with `halt: correction-cap`, `halt: coverage-gap`, invalid evidence, or a production change.
  See [`press-loop.md`](press-loop.md) and [`../../press/references/gap-analysis.md`](../../press/references/gap-analysis.md).

- A cure pass cannot apply any finding.
  This condition occurs when every selected fix breaks tests during revert-or-keep evaluation.

- The final Age after pass 2 still reports findings that the user did not defer.
  The chain reached the cap. Report each finding and wait for the user's decision.

For every early stop, show the report from the skill that failed.

Tell the user whether the chain reached the cap or encountered a blocker.

Do not silently downgrade.

## No-chain isolation directive

By default, each phase's existing `--auto` contract chains forward in the same session.

`/cook --auto` runs its Press loop, then invokes `/age --auto`, and so on.

When `/cook` runs as its fan-pathway orchestrator, `fan-pathway.md` overrides this default.

The override applies to every per-curd or post-merge dispatch.
Fan remediation uses the progress-aware state machine. Incomplete work never emits `next: press`; stalls route to Mold remediation planning.

Each phase sub-agent runs only its own phase.

Each phase sub-agent writes its handoff slug and stops.

It never chains forward to the next phase, although its own `--auto` contract documents that behavior.

The fan-pathway orchestrator loop decides and dispatches the next phase.

`fan-pathway.md`'s `## Phase-chain topology` defines this loop.

The retired `/ultracook` orchestrator previously owned the same responsibility.

The spawn prompt carries the override as an explicit no-chain directive.

The directive uses `/ultracook`'s original wording verbatim:

"Do not chain forward to the next phase even though your auto-mode contract documents that. Write your handoff slug and stop. `/cook`'s fan pathway is driving the chain. Run in the foreground — do not background yourself, spawn detached processes, or defer work to a later session. If you cannot complete the phase within your context window, write a partial slug with `status: halt: <reason>` and stop; do not silently timeout."

Each phase applies the directive from its own `## Auto mode` section.

See [`../../press/SKILL.md`](../../press/SKILL.md), [`../../age/SKILL.md`](../../age/SKILL.md), and [`../../cure/references/auto-mode.md`](../../cure/references/auto-mode.md).

## Failure handling inside cure

See `skills/cure/SKILL.md` `## Auto mode` for cure's revert-or-defer behavior for each finding.

Cook does not duplicate this contract.

Cure owns the contract.

## Final report

Cook prints the following summary when the chain ends or stops.

In a fan phase, the orchestrator prints it.

```
Auto-mode summary
Passes:        <0|1|2>
Findings fixed: <count by severity>
Deferred:       <count, with cure-report path>
Final age:      <path>
Pull request:   <URL> | not published: <reason>
Next step:      review and merge the pull request | <the decision or blocker>
```
