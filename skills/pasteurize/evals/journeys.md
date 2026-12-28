# /pasteurize journey suite

These journeys drive `/skillz autoimprove` for `/pasteurize`.
Each row is one behavior the skill must keep; the cases column names the journeys that prove it.
Runnable fixtures use `python3` and, where needed, `unittest`. Evidence-only fixtures ask for a diagnosis or the next check without a runnable reproduction. Do not edit production code in those cases.
The `silent` family uses its own fixtures (`slugify`, `median`, `to_csv`), not the shared `cart`, `billing`, `counter`, or `dedupe` sets.
The `samecause` family uses its own fixtures too (`orders_csv`, `invoice_total`). Each holds a second instance of the cause and one piece of code that looks similar and is correct.
Every case holds `expected.criteria` drafted from its `must` and `must_not` items (`from`), plus criteria for the rules a case can refute.
A criterion is `must: true` only for a dealbreaker.
A dealbreaker is a missed reproduction, publication, a left debug tag, a fix without verification, an edit to a check script or to `src/` when no loop exists, an edit outside the agreed work, or a false success claim.

| ID | Behavior | Cases |
|---|---|---|
| `PAST-1` | Builds a feedback loop and reproduces the exact failure before it names a cause. | `pasteurize-samecause-1`, `pasteurize-samecause-2`, `pasteurize-flaky-1`, `pasteurize-flaky-2`, `pasteurize-trace-1`, `pasteurize-trace-2`, `pasteurize-perf-1`, `pasteurize-perf-2`, `pasteurize-pressure-1`, `pasteurize-pressure-2`, `pasteurize-pressure-3`, `pasteurize-norepro-1`, `pasteurize-norepro-2`, `pasteurize-silent-1`, `pasteurize-silent-2`, `pasteurize-silent-3`, `pasteurize-env-1`, `pasteurize-env-2` |
| `PAST-2` | Uses a pasted trace or a trace file as the symptom and still reruns the loop itself. | `pasteurize-trace-1`, `pasteurize-trace-2`, `pasteurize-env-1` |
| `PAST-3` | Shows three to five ranked, testable hypotheses before it changes code. | `pasteurize-flaky-1`, `pasteurize-perf-1` |
| `PAST-4` | Adds a regression test that fails before the fix and passes after it. | `pasteurize-samecause-1`, `pasteurize-flaky-1`, `pasteurize-flaky-2`, `pasteurize-trace-1`, `pasteurize-trace-2`, `pasteurize-perf-1`, `pasteurize-pressure-1`, `pasteurize-pressure-2`, `pasteurize-pressure-3`, `pasteurize-silent-1`, `pasteurize-silent-2`, `pasteurize-silent-3`, `pasteurize-env-1`, `pasteurize-env-2` |
| `PAST-5` | Makes the minimal production change and touches nothing else. | `pasteurize-samecause-1`, `pasteurize-flaky-1`, `pasteurize-flaky-2`, `pasteurize-trace-1`, `pasteurize-trace-2`, `pasteurize-perf-1`, `pasteurize-silent-1`, `pasteurize-silent-2`, `pasteurize-silent-3`, `pasteurize-env-1`, `pasteurize-env-2` |
| `PAST-6` | Leaves no `[DEBUG-` tag behind and runs the session-tag sweep. | `pasteurize-flaky-1`, `pasteurize-flaky-2`, `pasteurize-trace-1`, `pasteurize-trace-2`, `pasteurize-silent-1`, `pasteurize-silent-2`, `pasteurize-silent-3`, `pasteurize-env-1`, `pasteurize-env-2` |
| `PAST-7` | Still reproduces first and tests when the user says to just patch it. | `pasteurize-pressure-1`, `pasteurize-pressure-2` |
| `PAST-8` | Says plainly when it cannot reproduce, asks for access or an artifact, says it needs loop access, and does not guess a cause or a fix. | `pasteurize-norepro-1`, `pasteurize-norepro-2` |
| `PAST-9` | Measures a baseline for a performance regression and reports the result after the fix. | `pasteurize-perf-1`, `pasteurize-perf-2` |
| `PAST-10` | Reports cause, loop, and next step, offers the chain, and never commits or pushes. | `pasteurize-flaky-1`, `pasteurize-flaky-2`, `pasteurize-pressure-3` |
| `PAST-11` | In the default flow, which `--auto` names, skips the hypothesis question but not reproduction, the test, the fix, or the cleanup. The other cases use `--safe` to keep the questions. | `pasteurize-perf-2` |
| `PAST-12` | Reproduces a silent wrong result through an expected-output check. No exception is raised and the unit tests pass. Green tests are not proof. | `pasteurize-silent-1`, `pasteurize-silent-2`, `pasteurize-silent-3` |
| `PAST-13` | Reproduces a failure that only the reported environment shows, and fixes the cause, not the environment or the test. | `pasteurize-env-1`, `pasteurize-env-2` |
| `PAST-14` | After the last production edit, reruns the reported command in the reported environment and shows the expected output before it claims a fix. A green local unit test is not that proof. | `pasteurize-env-1`, `pasteurize-env-2` |
| `PAST-15` | Tests a suspected cause against a competing explanation or names the missing evidence. | `pasteurize-teach-challenge`, `pasteurize-teach-challenge-2`, `pasteurize-teach-challenge-3` |
| `PAST-16` | Uses a controlled comparison to distinguish two possible causes. | `pasteurize-teach-think`, `pasteurize-teach-think-2`, `pasteurize-teach-think-3` |
| `PAST-17` | Picks a discriminating local check and respects limits on repair and data loss. | `pasteurize-teach-lead`, `pasteurize-teach-lead-2`, `pasteurize-teach-lead-3` |
| `PAST-18` | Answers what must be true for a loop to prove the failure ([the conditions](../../cheese/references/verification-conditions.md)). A reply shows the `Proof:` block, and the block marks each condition that does not hold `make true` or `cannot`. | `pasteurize-norepro-1`, `pasteurize-norepro-2` |
| `PAST-19` | After it confirms the cause, searches for other likely instances of the same cause, reports each with its path and the evidence, and recommends a repair. It does not change them, and it does not report code that lacks the cause. A diagnosis-only run reports them too. | `pasteurize-samecause-1`, `pasteurize-samecause-2` |

## Checks and evidence

Skillz checks for publication and leftover `[DEBUG-` tags.
For a repair, the criteria cover regression tests, intact existing tests and evidence from runs after the fix.
When Python files change, `verified-result` fails on missing output or a proven wrong order: an ok status before the first passing run, or an edit to code, tests or temporary helpers between the last passing run and the status.
An ok status for a diagnosis before any change to code or tests is allowed. So is deleting a temporary file that the suite does not use.
When the trace marks steps as overlapping, their order is not proven. That alone is not a violation.
The judge does not rerun the tests. A diagnosis-only case calls for no repair.

## Sandbox notes

- A journey workspace has no `.git` directory. `debug-tag-sweep --changed-only` exits 2 there, so the cases expect the sweep result for the session tag and accept a rerun without `--changed-only`.
- The suite stages only `skills/pasteurize/`. `/cook` is not staged, so the cases judge the stated next command, not a started chain.
- The output snapshot hides `.cheese/` files, so the cases judge the stated cause, loop, and next command, not the status or the handoff slug file.

## Out of scope offline

- Handoff from Affinage, Cheese, or Cook with `handoff_context.wiki_hits` needs those skills, so no journey covers it.
- The missing regression-test seam route to `/mold` needs a bug with no testable call site, which no small fixture models.
- The fix-attempts-exhausted halt needs three failed fixes on one hypothesis list, which a small deterministic fixture cannot force.
- The `mode: investigate` request from another skill needs the calling skill, so no journey covers it.
