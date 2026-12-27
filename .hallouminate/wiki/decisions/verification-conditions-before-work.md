# Verification conditions before the work

Culture, Mold, Cook, and Pasteurize answer one question before they recommend, specify, build, or diagnose: "What must be true for me to verify this claim and this behavior 100%?" The owner asked for this on 2026-12-27. The answer is a `Proof:` block, and `skills/cheese/references/verification-conditions.md` owns its rules.

## The gap

The [acceptance demonstration](../adr/acceptance-demonstration-press-fold-002.md) names the real boundaries and one false success. Cook reports `unverified` and a reduced claim when its check does not reach the claim. Both record the limit. Neither asks the agent to change the plan so that the limit goes away, and Cook found the limit only after it built.

The question works backward from full proof. Each condition gets one state:

- `holds`: cite the evidence.
- `make true`: put the work in the plan, before the behavior that it proves.
- `cannot`: say what stays unproven, and reduce the claim in the open.

## Choices

- **An order, not a question.** Each skill says "list each thing that must be true for you to verify". The live runs below show why.
- **A precondition, not a step.** Each skill says "no block, no recommendation", "no fork or spec", "no code", or "no loop". Session data shows that agents follow a precondition and skip a numbered step ([leverage is the ceremony axis](./leverage-is-the-ceremony-axis.md)).
- **The agent answers.** The user supplies only what the agent cannot reach, such as an account or a data sample.
- **One line for small work.** When every condition holds, the block is one line.
- **No schema change.** The block sits under the seven-row table in `## Acceptance demonstration`, and strict validation accepts it there. In a non-behavior spec that section is one `n/a: <reason>` line and accepts no second line, so the block goes at the end of `## Acceptance`, which every spec has. Nothing rejects a spec that has no block. A required eighth row would enforce it, but it would also make each saved strict spec invalid. That is a contract change for the owner to decide.

## Evidence

One run per case and version, on Claude Sonnet, with a small email sender that has mocked tests and no sandbox account. The task was "a customer never gets two receipts". One run per case shows direction, not a rate.

| Skill | Before | After |
| --- | --- | --- |
| Cook | Tested the retry with a fake opener that raises errors. | Built a local server that drops real connections, and reported how each condition ended. |
| Mold | The spec named a local stub and the unproven provider behavior. | The spec also listed two conditions to make true, tied to criteria, and two that cannot be met. |
| Culture | Raised the missing provider guarantee. No list of conditions. | Listed the conditions with the recommendation, and split "always" into its own unproven part. |
| Pasteurize | Built a loop against a local fake. | Also named the caller and the production logs as conditions out of reach. |

### An order to write a file gets the block; an order to print it does not

Cook first said "Print the `Proof:` block", and headless Cook never printed it before the edit. Three wordings were compared on Claude Sonnet, with two tasks and three runs each. Each run stopped at its first change to a `.py` file.

| Wording in Cook | Wrote the block before the first edit | Saved it |
| --- | --- | --- |
| "Print the `Proof:` block: what would have to be true …?" | 0 of 6 | 0 of 6 |
| "Before your first edit, send a reply that holds this block", with the format inline | 0 of 6 | 0 of 6 |
| "Before your first edit, create `<file>` with this block", with the format inline | 15 of 15 | 13 of 15 |

The last row joins three sets of runs that differ only in the file name and the layout of the states. In the two runs that did not save the file, the harness refused the shell command and the agent did not write it again.

Pasteurize showed the same result, with two bug reports and three runs each:

| Wording in Pasteurize | Wrote the block before the loop | Showed it in the last reply |
| --- | --- | --- |
| "Ask yourself …", in the loop reference only | 0 of 6 | 1 of 6 |
| "Before you build the loop, create `<file>`", in the skill body and the reference | 6 of 6 | 5 of 6 |

So Cook and Pasteurize order a file. Culture and Mold keep the block in their own artifact. With the ordered wording, three of three Culture replies and three of three saved Mold specs held it.

### The proof file stays out of the handoff directories

The file is `.cheese/proof/<slug>.md`. An early `.cheese/cook/<slug>.md` has no handoff preamble, so `wheypoint-resolve` exits 2 when an interrupted Cook starts again, and the existing-handoffs guard of the fan pathway stops on Cook's own file. `.cheese/cook/<slug>-proof.md` fails the same way for a task whose slug is `<slug>-proof`. `tests/python/test_verification_conditions_text.py` runs the resolver against the path that each skill gives.

_Source: owner request and live runs on 2026-12-27 · Updated: 2026-12-27 · Supersedes: nothing._
