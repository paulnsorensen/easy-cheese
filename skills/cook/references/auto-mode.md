# /cook — Auto mode chain mechanics

This file defines the full mechanics for `--auto`, the autonomous pipeline switch.

It defines the per-step chain, two-cure-pass cap enforcement, early-stop conditions, no-chain isolation for the fan pathway, and the final-report template.

`SKILL.md`'s `## Auto mode` contains the one-paragraph summary and the publishable-gate rule. This file defines all behavior after that summary.

## Cook entry preflight

`--auto` uses the same `cook(spec_ref, correction = false)` contract as manual Cook.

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
   Cook then invokes `/age <slug> --auto`.
   Cook appends `--open-pr` only when the user supplied that flag.
   `--open-pr` is publication permission, and auto mode never creates it.
   Without that flag, the chain stays commit-only.
   Cook also forwards `--hard` when the user supplied it.

2. The chain is cook with its Press loop, then age, cure, age, and so on.
   Non-behavior work skips the Press loop.
   Cook halts on `halt: correction-cap`, `halt: coverage-gap`, and `halt: press-round-limit`.
   Press reports `blocked` for invalid evidence or a production change.

3. `/age <slug> --auto` writes the report.
   Only a nonempty eligible selection invokes `/cure <slug> --auto --stake medium+` (see `../../age/references/handoff-detail.md` § Dispatch).
   With no eligible ids, stop and surface any holds.
   Every Age dispatch carries the pipeline slug, `--auto`, and any user-supplied `--hard`.

4. `/cure --auto --stake medium+` bypasses the selection gate.
   It applies only the locked ids (see `../../cure/references/selection.md` § Auto-mode selection).
   It then invokes `/age <slug> --scope <touched-paths> --auto` for verification.
   The scoped call keeps the pipeline slug, because Age needs it for its lock and its report path.
   Never dispatch `/age --scope <touched-paths> --auto` without the slug.
   The call also forwards `--hard` when the user supplied it.

5. In the linear chain, the age → cure cycle has a maximum of **two cure passes total**.
   Each pass applies only that review's eligible selection. Never restore skipped or deferred findings.
   After pass 2, the chain stops and writes a final summary.
   The chain stops even if new findings remain.
   This fixed two-Cure behavior does not change.

6. In the linear chain, `/cook` never invokes `/plate`.
   At the chain terminal, `/cure` dispatches `/plate` for an existing pull request.
   For a new pull request, `/cure` dispatches `/plate` only when the user supplied `--open-pr`.
   In the fan pathway, the Cook orchestrator owns its own terminal `/plate` dispatch.
   `/plate` honors explicit topology.
   Otherwise it decides the shape without asking, also under auto.

## Cap enforcement

The chain length enforces the two-cure-pass cap. Age does not enforce the cap.

Age starts in a fresh context for each pass. Therefore, age cannot count prior passes.

Each Age pass takes the report's `next:` from `findings recommend`.
That value is informational for cap enforcement. It does not select fixes.

Before the cap, dispatch Cure for the eligible ids, even if a clear pick falls outside the recommendation.
With no eligible ids, stop and surface any holds, even if the report says `next: cure`.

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

- Two cure passes complete.
  This condition is the success path.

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

The skill that ends the chain prints the following summary.

On the success path, the final `/age --auto` prints it after the chain reaches the two-cure-pass cap.

On an early stop, the skill that identifies the blocker prints it.

```
Auto-mode summary
Passes:        <1|2>
Findings fixed: <count by severity>
Deferred:       <count, with cure-report path>
Final age:      <path>
Next step:      review the diff, then /plate when ready
```
