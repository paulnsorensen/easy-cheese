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

Reuse Affinage's surface score. Read `../../age/references/fan-out.md` from Age's trusted installation.
Follow its procedure inline from “Collect static evidence” through “Questions and prior evidence”.
Age uses its own resolved archive path for `review-evidence` and `review-instructions`.
Include every changed path, even at zero weight. Reuse the results in step 6's plan; do not start another review.
Compare the last reviewed head, base and dependency closure with the current ones. A new base touching the runner can invalidate a check at the same head.
A repeated CI notice alone does not. Reconcile repeated failures and known threads inline, retaining all reply IDs.
Carry `checks`, `cleared` and any `budget` into the request, scoped Cure follow-up and every resume.
If a gate is still required, satisfy it with current evidence. Do not infer a handoff or skip it because the remaining worker count is zero.
Use `entry="affinage"`, `comments=<unresolved-thread-count>`, and `ci_class=<"passing"|"failing"|"red"|"flaky"|null>` alongside `context`.
Take the unresolved thread count from step 5.
Comment count and CI can raise workload effort. They do not request deep dispatch or a gap sweep.
Use normal review effort unless the user explicitly selects quick or deep.

Run `python3 skills/affinage/scripts/affinage.pyz age-route <request.json>`.
The command reads the contextual request and emits a deterministic subject plan.
Pass the complete plan and its evidence to `/age` once. Only `dispatch_batches` names workers; account for any unmet independence.
Then treat each `/age` finding as an additional claim.

## Step 7 — Grading rules

- Grade every failed check, including build, compile, lint, type, and test failures.
- Send failed checks to `/cure` like test failures.
- Tag each CI finding with `[from-check:<job>]`.
- Keep the existing dimension and severity for each fresh review finding.
- Tag each fresh review finding with `[from-age:<dimension>]`.
- Remove a duplicate fresh review finding when a reviewer reports the same defect.
- Keep the reviewer claim because it requires a reply.
- Record `CHANGES_REQUESTED` as `reviewer-asserted:` metadata.
- Do not use reviewer urgency to calculate severity.

Use these report sections:

- Put grounded claims with contained fixes in `## Blocker`, `## High`, `## Medium`, or `## Low`.
  Add a `[<dimension>:<severity>]` tag to each claim.
  Map style and quality claims to `deslop`.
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
