# Flow command and reason details

Use this file for `## Flow` steps 2, 3, 5, 6, 7, 10, and 14.
It gives exact commands, exit codes, and grading rules.

## Step 2 — Fetch PR status

Run `python3 skills/affinage/scripts/affinage.pyz pr-status <pr>`.
The command returns JSON with build status, failed check summaries, failed test names, and merge state.
Each failed check summary includes approximately 10 final log lines.

- **`logs_expired: true`** in the JSON output means CI fails, but no failed check has usable logs.
  Write `status: halt: pr-status-logs-expired` and stop.
  Tell the user to rerun failed jobs with `gh run rerun <run-id> --failed`.
  Read `<run-id>` from the `/actions/runs/<id>/` URL segment or `gh pr checks`.
  Then tell the user to run `/affinage` again.
- **A nonzero exit** means the PR or GitHub status is unavailable.
  Exit 4 identifies a PR or API error.
  Exit 2 identifies a missing `gh` binary.
  Write `status: halt: pr-status-unavailable` and stop.

## Step 3 — Check out the PR

Compare `git branch --show-current` with the PR head from `gh pr view <pr> --json headRefName`.

- **Same branch.** `gh pr checkout <pr>` fast-forwards it with `git merge --ff-only`.
  Skip the checkout after the merge-conflict path.
  Git refuses that merge while an uncommitted `/melt` merge leaves `MERGE_HEAD`.
- **Different branch.** Run `git status --porcelain` first.
  Git carries uncommitted edits across a branch switch, so they would reach terminal `/plate`.
  Any output stops with `status: halt: pr-checkout-dirty-tree`.

## Steps 4 and 5 — Threads and review bodies

Run `python3 skills/affinage/scripts/affinage.pyz pr-threads <pr> [--include-outdated] [--handle <login>]`.
The command resolves the handle from `--handle`, `RESPOND_GH_HANDLE`, `gh api user`, then `git config user.name`.
It prints one JSON object:

- `pr`, `repo`, and `handle`.
- `threads`: each unanswered inline thread.
  Fields: `thread_id` (GraphQL node ID), `root_comment_id` (REST ID), `path`, `line`, `author`, `body`, `url`, and `outdated`.
  The root comment is the only claim of a thread.
- `review_bodies`: each nonempty review body, once per review.
  Fields: `review_id`, `author`, `state`, `body`, and `url`.
  The command omits reviews that the handle wrote.
- `skipped`: counts for `resolved`, `answered`, and `outdated`.
- `unresolved_count`: the number of `threads`.
- `truncated`: true when a GraphQL page limit hides threads or comments.

A thread is answered when it is resolved.
A thread is also answered when the handle wrote any comment after the root comment.
A bot acknowledgement after the handle's reply does not reopen the thread.
The command skips an outdated thread (`position: null`) unless `--include-outdated` is set.
Exit 2 means gh or the handle is missing.
Exit 4 means a gh or API error.

## Step 6 — Fresh review

Score the PR diff with the `review-surface` command.
Run `python3 skills/affinage/scripts/affinage.pyz review-surface --repo . <base>...HEAD`.
Use the complete PR range against its base branch.
Step 3 checks out the PR, so use `origin/<base>...HEAD`.
Do not use the bare `HEAD` default because it scores only uncommitted changes.

Collect evidence once. Include every changed path, even at zero weight.
Compare the last reviewed head, base and dependency closure with the current ones. A new base touching the runner can invalidate a check at the same head.
A repeated CI notice alone does not. Reconcile repeated failures and known threads inline, retaining all reply IDs.

Start `/age origin/<base>...HEAD --slug pr-<n>` once in caller-owned mode with `publisher: /affinage`.
Use `entry: age` for the real review; Affinage grades comments and CI inline.
Pass the unresolved thread count and CI status as context. They do not choose Age's effort or launch reviewers.
Carry reusable `checks`, `cleared` evidence, and cumulative budget (`limit`, `spent`) into Age, scoped Cure follow-up and every resume.
If required independence is unmet, report it separately and keep the fresh review gate open. Do not proceed to automatic fixes.

## Step 7 — Grading rules

Read the prior Affinage report before replacing it, even when step 6 did not run.
Treat each fresh Age finding as an additional claim when step 6 ran.
Carry each unresolved prior hold with its evidence and severity. Match duplicates by verified identity, not by location alone.
If hold data is missing or a match is ambiguous, stop before replacing the report or selecting findings.

- Grade every failed check, including build, compile, lint, type, and test failures.
- Send failed checks to `/cure` like test failures.
- Tag each CI finding with `[from-check:<job>]`.
- Keep the dimension, severity and recommendation for each copied Age finding. Copy its evidence and any two-space-indented `- dispute: <nonempty reason>` subline verbatim.
- Add `source: from-age:<dimension>` to the copied finding.
- Deduplicate only after verifying the same defect, not just the same location. When a comment or CI claim duplicates an Age finding, carry over its hold, evidence and severity. Keep each comment's reply identity.
- Keep held rows in their severity section, regardless of fix cost.
- Stop before selection if identity or the hold is ambiguous. Require explicit resolution before eligibility.
- Record `CHANGES_REQUESTED` as `reviewer-asserted:` metadata.
- Do not use reviewer urgency to calculate severity.

Use these report sections:

- Put grounded claims with contained fixes in `## Blocker`, `## High`, `## Medium`, or `## Low`.
  Add a `[<dimension>:<severity>]` tag to each claim.
  Use `conventions` for a documented rule, `assertions` for a weak test, or the dimension that names the concrete harm. Do not infer authorship.
  Add a `source: from-comment:<id>` line so `/cure` can reply.
  Prefer a cheap fix to push-back.
- Put plausible claims that need outside evidence in `## Needs-investigation`.
- Put wrong or unsupported claims in `## Reviewer-rejected`.
- Also put valid but large claims in `## Reviewer-rejected`.
  Large claims have `fix-cost-now: moderate` or `sprawling`.
  Structural later work is also large.
  Reject a wrong claim.
  Defer a large claim.
- Put a claim that the current head already fixes in `## Already-addressed`.
  Cite the fixing commit and the line that proves the fix.
  Do not draft a reply. Resolve the thread at step 14.

## Steps 10 and 14 — Reply rules

Draft these replies at step 10. Do not post at step 10.
Post each approved reply at step 14 with `python3 skills/affinage/scripts/affinage.pyz post-reply`.
Do not post with `gh api` because it omits the required attribution.

- Post the prepared push-back for `Reviewer-rejected` claims.
- Do not post a general acknowledgement for `Needs-investigation` claims.
- Name the exact evidence that can confirm each investigation claim.
- State that a follow-up will report the result.
- Offer to run the investigation before you post.
- Use `/pasteurize` for a regression test.
- Use `/briesearch` for evidence outside the diff.
- Post the actual result when the user accepts the investigation.
- Post the explicit follow-up note when the user declines.
- Do not reply to `[from-check:<job>]` or `[from-age:<dimension>]` findings.

## Step 14 — Resolve already-addressed threads

Resolve each approved `## Already-addressed` thread with its `thread_id` from step 4:

```bash
python3 skills/affinage/scripts/affinage.pyz resolve-thread <thread_id>
```

The command prints `{"thread_id": ..., "resolved": true}` after GitHub confirms `isResolved: true`.
It exits 4 with an error when the thread stays unresolved.
Do not post a reply to a resolved thread.
