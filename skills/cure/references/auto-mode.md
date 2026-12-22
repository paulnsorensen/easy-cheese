# Automatic mode for Cure

Read this file before `/cure --auto --stake <floor>`.
It defines worker exceptions, the puncture clause, and the empty selection case.

## Per-finding flow

- Skip the selection list and the handoff gate.
- Keep locked ids. Otherwise select every finding that meets the severity floor (`selection.md` § Auto-mode selection).
- Render the brief per `selection.md` § Coder brief before the first dispatch.
- Apply one finding at a time.
  Implement its `recommendation:` as the locked decision and keep its `invariants:` true.
  A rebuttal goes under `### Deferred`; auto mode never substitutes a fix silently.
  Run the narrowest proving test after each fix.
  Revert a fix that breaks a passing test or project gate.
  Put it under `### Deferred` with the test name and failure summary.
  Continue with the remaining findings.
- After all findings, invoke `/age <slug> --scope <touched-path> [--scope <touched-path>] --auto`.
  Repeat `--scope` once for each touched path.
  Forward `--open-pr` and `--hard` when they are in scope.
  Skip the handoff gate.
- The caller of the chain enforces the two-pass cap: Cook through its fixed chain length, otherwise the parent per `selection.md` § Auto-mode selection.
  Neither Cure nor Age tracks the pass count.

## Final publication

When Age returns `next: done`, run § Post-PR write-back in `post-pr-writeback.md`.
Then dispatch `/plate` once.
It updates an open PR automatically.
With `--open-pr`, it applies the explicit layout and review rules before a new PR.

A Cure worker from the Cook fan pathway does not invoke `/plate`.
The orchestrator owns commit and publication.

When `handoff_context.source_skill` is `/affinage`, do not invoke `/plate`.
Affinage posts its GitHub replies and owns final publication.

With `--auto --hard`, dispatch `/plate --hard` when Age returns `next: done`.
Do not invoke `/hard-cheese` directly.
`/plate` gives the completed artifact list to the metacognitive gate.
A failed hard gate stops publication.
In a non-TTY environment, report that `--hard` requires an interactive TTY.

Write an empty Cure report only when the resolved selection is empty.
For an unlocked floor with no matches, use `### Applied: (none — no findings meet <floor>)`.
Then continue to the automatic handoff and report `auto chain clean`.

## Cook fan pathway

Cook can dispatch Cure as a phase-only worker.
`/ultracook` is retired, but its no-chain contract remains in this pathway.
This case includes one curd and a curd in a wave.
Honor the no-chain and no-push override.

For one curd, apply the selected findings and write `.cheese/cure/<slug>.md`.
Put the handoff slug first and set `next: age`.
Then stop.
Do not invoke `/age <slug> --scope <touched-path> --auto`.
The orchestrator reads the slug and dispatches Age.

For a wave curd, apply the findings and write the Cure slug.
Then stop.
Do not invoke `/plate` or change the remote.
The Cook fan pathway owns final commit and publication.

In both cases, suppress final `/plate` dispatch.
