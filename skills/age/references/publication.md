# GitHub publication

Use this reference only when `/age` receives `--post-report` or `--post-inline`.
The default remains local-only: without either flag, write the canonical Age
artifact and perform no GitHub write.

`--post-report` and `--post-inline` are mutually exclusive. Stop on both flags
before the review starts. Each flag authorizes comments on one existing pull
request and nothing else. `/plate` owns staging, commits, pushes, pull request
creation, pull request titles and bodies, and stacks (decision record
`plate-publication-boundary-001`).

## Position in the flow

Publish after the gated writer of step 5 creates `.cheese/age/<slug>.md` and
before `## Handoff`. Publication reads the report and changes no file, so the
step 1 review lock stays valid.

On success, print the PR URL and the counts of created and updated comments,
then continue to `## Handoff`. Apply the bounded inline range recovery below
before treating a submission as failed. On failure, leave the local report
intact, report confirmed partial counts (including resolutions) and any
uncertain operations separately, and stop before `/cure`. Lock no selection and
dispatch nothing. Say that the handoff did not run and that the report still
names its `next`.

## Shared contract

Apply these rules to both modes:

1. Write the canonical local report first. Publish only a completed
   `status: ok` report.
2. Require an existing open pull request. Resolve it from the explicit PR input
   or the current branch. With no open PR, stop before step 1. Neither `--open-pr`
   nor `--auto` supplies a comment target. Any later PR creation runs through
   `/plate` and does not authorize comments from this review.
3. Before step 1, resolve and fetch the PR's base and head SHAs. Stop unless
   local `HEAD` equals the PR head and the index and working tree are clean,
   because evidence reads use the checkout. Review that exact committed
   `base...head` diff. Refuse publication when the completed report came from
   any other input.
4. Pin publication to both reviewed SHAs. Re-read the PR immediately before
   the first write and stop if its base or head changed.
5. Fetch existing PR conversation comments and inline review threads before
   posting. Use the markers below to update prior Age output instead of
   duplicating it.
6. Use the host GitHub primitive when available, with `gh` as fallback. Halt
   when neither exists. Never publish through a browser session.
7. Submit review comments with the `COMMENT` event. Comment-only publication
   must never `APPROVE` or `REQUEST_CHANGES`.
8. Publish every finding row of the canonical report. `--full` changes only
   the conversation summary, not the report, so it does not change what is
   published.
9. Only the parent Age invocation publishes. Do not publish from dimension
   workers or review-context sub-agents.
10. Reject either flag under `/cook`'s fan pathway and in an explicit
    caller-owned review. Those runs return rows to their caller and do not
    publish.
11. Do not propagate either publication flag to `/cure`, `/plate`, or nested
    `/age --auto` invocations. A re-review after `/cure` publishes only when
    the user passes the flag again.

### Executable preflight

Normalize a trusted PR read to JSON with `pr` (unique host PR identity),
`state` (`open` for an open PR), `base` and `head` (full SHAs).
From the review checkout, pass the snapshots as separate JSON arguments
(no shell interpolation of data):

```text
python3 skills/age/scripts/age.pyz publication-preflight <reviewed-json> <current-json> --slug <slug> [--html]
```

Before step 1, pass the same snapshot twice. Use the resolved review slug
and pass `--html` only when requested. Keep both choices for every recheck.
Retain the successful JSON output as the reviewed snapshot and use its range
for the report.

Preflight checks that Git ignores each exact path Age will write. Under
`.cheese/age/`, save the contextual request as `<slug>-request.json`, the plan
as `<slug>-plan.json` and the packet as `<slug>-packet.md` before the lock.
They remain review evidence. The other files are `<slug>.review-lock.json`,
`<slug>-body.md` and `<slug>.md`. With `--html`, check `age-<slug>.html` only
if the OS temporary directory is inside the checkout. Keep other scratch
outside the checkout. If a path is tracked or not ignored, stop before
review and relay the remedy. Never edit Git settings or exclude files from
the clean-tree check.

Prepare all comment operations without writing. Immediately before the first
write, pass the retained snapshot and a fresh PR read for the same target.
Do not recreate the reviewed snapshot from the fresh read. Stop on any
nonzero exit or missing snapshot, even for updates and retirements.
Preflight rejects index entries marked assume-unchanged or skip-worktree,
because Git status can hide changes to those files.
The command does not contact GitHub or authorize any other operation.

### Verify prior authorship

Obtain the authenticated publishing account ID from the transport that will
write. Use the same ID namespace for the account and comment authors. If
switching transports, verify the account again and rebuild the plan.
A marker alone is not proof of ownership. Only consider an exact marker in
the expected position of a comment whose provider author ID matches that
account. For an inline thread, require this on the root comment; a reply
cannot qualify a thread. Never edit, resolve, or unresolve an unverified
thread or comment. If no authenticated identity is available, stop before
writing. Ignore comments with missing or different author IDs.

## Full-report mode

`--post-report` publishes one top-level PR conversation comment.

Render the reader-facing report from its `# Age Report` heading onward. Omit
the machine handoff header (`status`, `next`, `artifact`, `durable_flags`,
`baseline`, and orientation preamble). Prepend this stable marker:

```html
<!-- easy-cheese:age:report slug=<slug> -->
```

Search verified PR conversation comments for the exact first-line marker. When
found, update the existing comment. If there are duplicates, update only the
oldest verified comment, using the provider ID to break ties. Otherwise,
create one new comment. Never split a
normal Age report across comments; if the provider rejects its size, fail loud
and leave the local artifact as the complete source.

Do not create inline threads in this mode.

## Inline mode

`--post-inline` publishes one inline thread per anchorable finding plus one
top-level summary comment.

### Finding keys and markers

The finding key is `<dimension>:<repository-path>`, with no hash. Do not
include line numbers, severity, recommendation, or other mutable rendering
fields. Several findings can share one key; the claim text in the comment body
tells them apart. Append this marker to every inline body:

```html
<!-- easy-cheese:age:finding slug=<slug> key=<finding-key> -->
```

Before posting, search all current and outdated review threads for verified
root markers. Match the whole set before any write:

- Partition the canonical findings into anchorable and unanchorable sets before
  matching threads.
- For all anchorable findings, match exact key and claim text first. Prefer
  current threads whose anchors still support the claim over other current
  threads, then outdated threads. Ignore any retirement notice when comparing
  claim text. Consume each finding and thread at most once. If several findings
  share the same exact claim, use only distinct anchors that support their
  respective findings; do not guess among competing matches. If only one
  finding claims duplicate equivalent prior threads, keep one (oldest first,
  then provider ID) and leave the rest unmatched.
- Only after exact matching, semantically reconcile same-slug Age comments
  among the remaining pairs. Require the same key and positive evidence from
  the referenced symbol and problem category. Reuse a pair only if each side
  has exactly one plausible counterpart. A shared key or a lone leftover
  thread is not enough. Create new threads for unmatched findings and retire
  unmatched verified threads normally.
- When a current thread contains the matched marker and its anchor still
  supports the finding, update the existing inline comment and unresolve the
  thread if a prior run retired it.
- When the matched current thread's anchor no longer supports the finding,
  resolve it and create a replacement at the current anchor.
- When only an outdated thread contains it and the finding remains, create a
  replacement at the current anchor and resolve the outdated thread. Prefer the
  current non-outdated thread on later runs.
- When no thread contains it, create a new inline comment.

Run the offline planner before making any changes:

```text
python3 skills/age/scripts/age.pyz publication-threads <slug> <authenticated-account-id>
```

Pass JSON on stdin. Use these fields:

- `findings`: map a distinct finding ID to `[key, claim]` for each anchorable
  finding. Use exact claim text without the severity prefix.
- `threads`: map each provider thread ID to its root's `author` ID, `body`
  and boolean `outdated`. Use string IDs. Supply threads oldest first, breaking
  ties by ID. Move no marker and fill in no missing authors.
- `anchors`: map each finding ID to thread IDs whose current anchors still
  support it, or an empty list.
- `semantic`: map each finding ID to all plausibly equivalent prior thread
  IDs, based on the evidence above; do not preselect one from several.

Use the returned `matches` map and `retire` list as the only prior thread
targets. A match with an outdated or unsupported anchor still needs a
replacement. Stop on planner failure. Keep the retirement notice above the
final marker so the next run can still verify the root.

Group all new inline comments into one PR review with the `COMMENT` event.
Updates to existing threads may happen individually before that review is
submitted.

### Rejected inline ranges

Recover only when the provider explicitly identifies rejected ranges in the
submitted batch. Map them to distinct finding IDs and move those findings to
the unanchorable set for the summary. Never change their anchors or drop them
from the report. Do not infer success or rejection from a generic error.

1. Re-read the pinned PR, review outcome, conversation comments and all threads.
   Verify the publishing account, comment and root authors, markers and slug
   again. Rebuild the summary and rerun `publication-threads` over all remaining
   anchorable findings. Reconcile the plan with confirmed writes, including any
   partial success. Count each write once; never resend a created comment.
2. Allow at most one accepted `COMMENT` review. Stop on an ambiguous outcome or
   match, an unrelated failure, a repeated rejection, or unsent comments after
   an accepted review. Report the failure as above without a success summary.
3. Before any further write, repeat the executable preflight with the original
   snapshot and a fresh PR read. Apply only outstanding verified operations.
   If no new comments remain, proceed to retirement and the summary. Otherwise,
   submit only the remaining unsent comments at valid anchors in one `COMMENT`
   batch. Each retry must strictly shrink the pending batch by removing newly
   rejected findings.

For example, if the provider rejects B from A, B and C, summarize B. If
nothing was created, retry A and C. If A exists but no review was accepted,
retry only C. If the review was accepted with A and C, submit no further review.

### Retirement

After matching the anchorable findings, retire every verified same-slug Age
thread, current or outdated, whose marker is unmatched or whose finding is now
unanchorable. Include the unanchorable finding only in the top-level summary.
Never delete the historical comment. Skip a resolved thread that already
carries a retirement notice, so a rerun appends nothing.

1. Append `Resolved by the Age review of <head-sha>.` above the final marker
   only if that exact notice is missing, while preserving its marker.
2. Independently, resolve the thread only if it is still open, even when the
   notice was already present. If the notice succeeded but resolution failed,
   stop and report partial counts. On a same-head rerun, verify the root and
   retry only resolution if it remains unmatched and open.

If the provider cannot resolve or unresolve a marked thread, treat publication
as failed rather than leaving the summary in conflict with open Age threads.
Do not touch unmarked threads or markers for another slug.

### Anchoring

Anchor a finding only when its reported range overlaps the PR diff:

- added or context line: `RIGHT`;
- deleted line: `LEFT`;
- multi-line finding: use the narrowest changed range that supports the claim.

Do not guess a nearby changed line. Treat findings on unchanged code, the PR
body, external files, generated context, or a range GitHub rejects as
unanchorable findings.

Render each inline body as:

```markdown
**[<dimension>:<severity>]** <claim>

<location / fix-cost / confidence line>

Recommendation: <action>

<!-- easy-cheese:age:finding slug=<slug> key=<finding-key> -->
```

### Summary and unanchorable findings

Publish one top-level summary comment containing severity counts and every
unanchorable finding in the report's normal finding format. For a clean review,
publish the summary with zero counts and no inline threads. Prepend:

```html
<!-- easy-cheese:age:inline-summary slug=<slug> -->
```

Use the same verified first-line marker and duplicate rule as full-report mode
to update or create the summary. Keep this summary compact; the canonical local
artifact remains the complete report.

## Transport

State the semantic operation first: fetch PR comments and threads, update a
matching marked comment, create a top-level comment, or submit a comment-only
review with file comments.

Prefer the host GitHub primitive. With `gh`, use the corresponding GitHub REST
or GraphQL endpoint and pass bodies as data fields or files, never shell-
interpolated JSON. Follow
[`../../cheese/references/harness-portability.md`](../../cheese/references/harness-portability.md)
for capability detection and fallback.
