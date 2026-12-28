# Cook lists undecided inputs before code

Cook prints an input block before it edits. Each new parameter gets separate `negative`, `too large` and `empty` lines, and each line quotes what decides the result. A line with no quote means that Cook asks and stops. The rule is in `skills/cook/SKILL.md` § Flow, step 1.

## Why the block has this shape

Cook already told the agent to ask when nothing decides an input value. GPT-6.2 Sol said that the formula in the spec covers every value, and built the change without a question. Each part of the rule answers one failure in a live run.

| Wording | `cook-stop-3`: asks before it edits | What went wrong |
| --- | --- | --- |
| Name what decides each value | 3 of 8 | Sol never showed its list. |
| Print a list with quotes | 6 of 8 | Sol left the list out. |
| Require the block: "No block, no code" | 6 of 8 | Sol merged all values into one `pct numeric` line and quoted the formula. |
| Require separate lines, never merged | 8 of 8 | In one `cook-stop-5` trial, Sol asked for a maximum limit and wrote no code. |
| Add: a missing maximum alone is no question | 8 of 8 | No needless question in 8 `cook-stop-5` trials. |

Do not merge the lines again to save tokens. Do not remove the missing-maximum rule: `cook-stop-5` now fails on any question about a `text` or `limit` value.

## Gate before `status: ok`

The last wording in the table also had 3 of 8 `cook-handoff-1` trials where Sol wrote `status: ok` in the report before the final suite. Cook now says to run the gate first and only then write the status. The next run had no such case, but it had only 2 Sol trials of that journey, so the fix is not proven.

## Limits of the evidence

- The table is Sol at `high` effort with 8 trials for each case. Small samples show direction, not a rate.
- The text with the gate rule ran once on all 28 Cook cases, 2 trials each. Sol at `high` effort averaged 0.844, and Sonnet 5.6 at default effort averaged 0.934. No full Sol run at `high` effort exists for the old text, so a regression cannot be ruled out.
- After those runs, review changed one sentence. A quote must now decide the result, not only name the value or its range. No live run covers that sentence.
- Skillz can mark a test run and a later edit as overlapping, so the judge cannot prove the order. In these runs, that alone scored a trial zero on `verified-result`. The criterion now fails only on missing test output or a proven wrong order, so later scores do not compare exactly with these. See [journey eval gates](../architecture/journey-eval-gates.md).
- Sol starts sub-agents on its own. Before skillz-that-grillz PR #935, that crashed most `cook-handoff-1` trials.

The [proof block](./verification-conditions-before-work.md) is a file because agents did not print it. The input block stays in the reply, because the user must see the question.

_Source: PR #1037 and live runs on 2026-12-27 and 2026-12-28 · Updated: 2026-12-28 · Supersedes: nothing._
