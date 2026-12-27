# Live runs test skill instructions

Limit offline behavior tests to the code a skill ships in `scripts/`. Static checks can verify required wording. Only a live run shows whether an agent follows the instructions. Do not write fake transcripts for journey cases.

Replacing the instructions of all 14 tested skills with “Do nothing” left the same 5,315 offline journey tests passing. Replaying hand-written transcripts tested the graders, not the skills.

Keep the [cases and behavior tables](../architecture/journey-case-authoring.md) for live runs. Keep the case-format checks. Whether to keep the [graders](../architecture/journey-eval-gates.md) is a separate decision.

_Source: owner's ruling and experiment, 2026-12-27 · Updated: 2026-12-27 · Supersedes: the rule in #1005 (`63ba272a`) that every case needs a passing and a failing example_
