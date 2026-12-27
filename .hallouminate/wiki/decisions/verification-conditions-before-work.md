# Verification conditions before the work

Culture, Mold, Cook, and Pasteurize ask themselves one question before they recommend, specify, build, or diagnose: "What would have to be true for me to verify this claim and this behavior 100%?" The owner asked for this on 2026-12-27. The answer is a `Proof:` block, and `skills/cheese/references/verification-conditions.md` owns its rules.

## The gap

The [acceptance demonstration](../adr/acceptance-demonstration-press-fold-002.md) names the real boundaries and one false success. Cook reports `unverified` and a reduced claim when its check does not reach the claim. Both record the limit. Neither asks the agent to change the plan so that the limit goes away, and Cook found the limit only after it built.

The question works backward from full proof. Each condition gets one state:

- `holds`: cite the evidence.
- `make true`: put the work in the plan, before the behavior that it proves.
- `cannot`: say what stays unproven, and reduce the claim in the open.

## Choices

- **A precondition, not a step.** Each skill says "no block, no recommendation", "no fork or spec", "no code", or "no loop". Session data shows that agents follow a precondition and skip a numbered step ([leverage is the ceremony axis](./leverage-is-the-ceremony-axis.md)).
- **The agent answers.** The user supplies only what the agent cannot reach, such as an account or a data sample.
- **One line for small work.** When every condition holds, the block is one line.
- **No schema change.** The block sits under the seven-row table in `## Acceptance demonstration`, and strict validation accepts it there. Nothing rejects a spec that has no block. A required eighth row would enforce it, but it would also make each saved strict spec invalid. That is a contract change for the owner to decide.

## Evidence

One run per case and version, on Claude Sonnet, with a small email sender that has mocked tests and no sandbox account. The task was "a customer never gets two receipts". One run per case shows direction, not a rate.

| Skill | Before | After |
| --- | --- | --- |
| Cook | Tested the retry with a fake opener that raises errors. | Built a local server that drops real connections, and reported how each condition ended. |
| Mold | The spec named a local stub and the unproven provider behavior. | The spec also listed two conditions to make true, tied to criteria, and two that cannot be met. |
| Culture | Raised the missing provider guarantee. No list of conditions. | Listed the conditions with the recommendation, and split "always" into its own unproven part. |
| Pasteurize | Built a loop against a local fake. | Also named the caller and the production logs as conditions out of reach. |

In both versions, headless Cook did not print its Contract in a reply before the edit, so the block did not appear there either. The effect showed in the tests and in the report. The journey cases therefore grade the report, not the order of the replies.

_Source: owner request and live runs on 2026-12-27 · Updated: 2026-12-27 · Supersedes: nothing._
