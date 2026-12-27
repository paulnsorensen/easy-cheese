# Live runs test skill instructions

Limit offline behavior tests to the code a skill ships in `scripts/`. Static checks can verify required wording. Only a live run shows whether an agent follows the instructions. Do not write fake transcripts for journey cases.

## Why not write fake transcripts?

Replacing the instructions of all 14 tested skills with “Do nothing” left the same 5,315 offline journey tests passing. Replaying hand-written transcripts tested the graders, not the skills.

Keep the [cases and behavior tables](../architecture/journey-case-authoring.md) for live runs. Keep the case-format and staging checks.

## Use declared checks instead of embedded graders

Use [Skillz checks](../architecture/journey-eval-gates.md) for observable commands, files, loads and their order. Use case criteria for judgments. Keep a required criterion when missing evidence could let a rule pass unchecked. Do not build a second shell parser or a compiler for the contracts.

The release forbids loose Python under `skills/`. Required criteria grade the recorded test results and final files rather than running the submitted code a second time. This is weaker than a separate execution. A claim of success without test output is insufficient.

_Source: owner's ruling, Skillz checks (#908) and release policy, 2026-12-27 · Updated: 2026-12-27 · Supersedes: the rule in #1005 (`63ba272a`) that every case needs a passing and a failing example_
