# Automatic mode for Cure

Read this file before `/cure --auto --stake <floor>`.
It defines worker exceptions and the empty selection case.

## Per-finding flow

- Skip the selection list and the handoff gate.
- Keep locked ids. Otherwise expand the severity floor (`selection.md` § Auto-mode selection).
- Exclude disputes after the floor or lock; retain the holds and stop on ambiguous carry. Render the brief before the first dispatch. With no eligible ids, start no fix.
- Apply one finding at a time.
  Implement its `recommendation:` as the locked decision and keep its `invariants:` true.
  A rebuttal goes under `### Deferred`; auto mode never substitutes a fix silently.
  Run the narrowest proving test after each fix.
  Revert a fix that breaks a passing test or project gate.
  Put it under `### Deferred` with the test name and failure summary.
  Continue with the remaining findings.
- After all findings, invoke `/age <slug> --scope <touched-path> [--scope <touched-path>] --auto`.
  Repeat `--scope` once for each touched path.
  Forward `--hard` when it is in scope. Copy `publisher` from the incoming `handoff_context`.
  Set `source_skill: /cure`, so that this Age returns its report to Cure and does not publish.
  Carry the review context from `selection.md` § Review context, including holds and cumulative Age spend.
  Skip the handoff gate.
- The caller of the chain enforces the two-pass cap: Cook through its fixed chain length, otherwise the parent per `selection.md` § Auto-mode selection.
  Neither Cure nor Age tracks the pass count.

## End of the chain

When Age returns `next: done`, return control to the skill that started the chain.
Cook, Age, or Affinage runs `/plate`. Cure never does.

When the selection has no eligible ids, write a no-fix report with `next: done` and return without scoped Age; no files changed.
Use `### Applied: (none — no eligible findings meet <floor>)` for an unlocked floor and list unresolved holds separately.
Report `auto chain clean` only when no findings or holds remain.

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
Do not change the remote.
The Cook fan pathway owns final commit and publication.
