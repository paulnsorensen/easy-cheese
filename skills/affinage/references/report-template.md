# Affinage report template

Use this example for `.cheese/affinage/pr-<n>.md`.
Keep the four-line handoff slug from `SKILL.md` before these sections.
Downstream skills parse that slug.

Each severity bullet uses the shared finding grammar.
The bullet holds one `[<dimension>:<severity>]` tag, then the location in backticks, then the summary.
`/cure` parses that grammar with `findings`.
Put the provenance tag on an indented `source:` line under the bullet.
Copy the exact two-space-indented `- dispute: <nonempty reason>` subline under a disputed finding. Keep its severity, evidence and recommendation visible.
The `## Needs-investigation` and `## Reviewer-rejected` sections do not use this grammar.
`/cure` does not parse those two sections.

```markdown
# Affinage Report — PR #<n>

## Orientation
<one or two facts about the PR and the graded claims>

## PR status
- Build: passing | failing (N jobs)
- Merge: clean | conflicts (resolved via /melt | needs human)
- Comments: K unresolved (M skipped as outdated)
- Fresh review: ran /age (N findings) | skipped (chained) | skipped (--no-age)

## Blocker
- **[security:blocker]** `src/auth.ts:42` — The code parses a token without validation.
  - source: from-comment:<id> · author: alice
  - location: contract · fix-cost-now: contained · fix-cost-later: structural · confidence: certain
  - reviewer-asserted: changes-requested
  - recommendation: Validate `authorization`. Return 401 when the header is absent.
- **[correctness:blocker]** `tests/auth.test.ts` — Three tests fail in CI job `test-suite`.
  - source: from-check:test-suite
  - location: contract · fix-cost-now: contained · fix-cost-later: structural · confidence: certain
  - recommendation: Add the absent null check. Then run the tests again.
- **[correctness:blocker]** `src/auth.ts:42` — `tsc` reports `'token' is possibly undefined` in CI job `build`.
  - source: from-check:build
  - location: contract · fix-cost-now: contained · fix-cost-later: structural · confidence: certain
  - recommendation: Narrow `token` before use. The build cannot pass until this compiles.

## High
- **[efficiency:high]** `src/api/users.ts:88` — The fresh review found a user fetch in each loop iteration on the hot path.
  - source: from-age:efficiency
  - location: module · fix-cost-now: contained · fix-cost-later: contained · confidence: speculating
  - recommendation: Move the fetch before the loop.
  - evidence: `src/api/users.ts:88` calls `fetchUser(id)` from inside the loop rather than once for the batch.
  - dispute: Readers disagree on whether the cache prevents per-item I/O. Hold until the production cache path is confirmed.
... (use the same format)

## Medium
... (use the same format)

## Low
- **[conventions:low]** `src/utils/format.ts:18` — `data` violates the project's rule to name collections by their contents.
  - source: from-comment:<id> · author: copilot
  - location: class · fix-cost-now: contained · fix-cost-later: contained · confidence: certain
  - recommendation: Rename `data` to `lineItems`. Send this cheap fix to `/cure`.
... (use the same format; keep every low row in the canonical report)

## Needs-investigation
- **[from-comment:<id>]** bob on `src/api/users.ts:108` — "This might break the analytics pipeline."
  - reason: The claim is plausible. The pipeline is in another repository.
  - suggested action: Read `analytics-svc/consumers/users.ts`.

## Reviewer-rejected
- **[from-comment:<id>]** copilot on `src/auth.ts:30` — "This needs `await`."
  - reason: `parseToken` returns `string`, not `Promise`. See `src/auth.ts:12`.
  - draft reply: "`parseToken` returns `string` here. No promise exists, so I will keep the current code."
- **[from-comment:<id>]** dana on `src/api/users.ts:60` — "Extract a generic repository layer."
  - reason: The change needs six files in two slices. It exceeds this PR scope.
  - draft reply: "This cross-slice refactor exceeds this PR scope. I will record it as follow-up work."

## Already-addressed
- **[from-comment:<id>]** erin on `src/auth.ts:55` — "Quote this variable."
  - reason: Commit `abc1234` quotes it. See `src/auth.ts:55`.
  - action: resolve the thread; post no reply.

## Confidence
<certain | speculating | don't know> — <one reason for the confidence>

## Next step
Send the eligible recommended findings to `/cure`. Report held findings without selecting them.
Hold prepared replies for the reply approval gate.
Post directly only in `--auto` mode.
Post replies only after terminal `/plate` publishes the fixes.
Show the cure selection gate when `--safe` is active or an ask reason exists.
```

When ten or more low findings exist, collapse only the displayed summary.
Keep every parseable row in `.cheese/affinage/pr-<n>.md` for `/cure` selection.

Omit empty severity sections.
Omit `## Needs-investigation`, `## Reviewer-rejected`, and `## Already-addressed` when they are empty.

Use the confidence scale from `../../age/references/voice.md`.
Use `certain` when direct evidence confirms the defect.
Use `speculating` when indirect evidence supports the defect.
Put a `don't know` claim in `## Needs-investigation`, not a severity section.

Use only `class`, `module`, `cross-module`, or `contract` for `location:`.
See [`../../age/references/grading.md`](../../age/references/grading.md).
