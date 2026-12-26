# ADR: plate owns the commit-to-PR publication boundary

**Status:** accepted (2026-07-14); amended 2026-09-28, 2026-12-21, and 2026-12-24; topology paragraph superseded 2026-10-15 by [[plate-publication-boundary-002]]

The publishing boundary previously spanned an external `/commit` skill, an external
`/pr-stack` skill, and raw `/gh` handoffs. That split left no single phase responsible
for making required artifacts durable before code was shared for review.

## Decision

`/plate` owns the complete local-to-review transaction: final artifact writes, project
validation, named-file staging, Conventional Commits, ordinary PR publication, and
stack-aware publication or maintenance.[^1] Raw GitHub inspection, review, CI, merge,
issue, release, and administration work remains outside `/plate`.

New-PR topology follows review shape before any commit or branch-layout mutation.[^2]
An explicit user choice is authoritative. Without one, `/plate` selects a single PR
without asking only when the work is one cohesive review unit; it recommends stacked PRs
and asks when there are independently reviewable ordered layers, and asks when the shape
is genuinely ambiguous. The criteria are cohesion and stable review boundaries, never
line or file counts. Parallel `/ultracook --open-pr` runs the same policy in topology
preflight before seed or worker commits, persists `plate_layout`, and reuses that
resolution at terminal publication rather than asking twice.[^4] A later `pr_plan` may
support a stack recommendation but cannot override an explicit or verified choice.
Updating an existing PR preserves its detected topology without asking again. A branch created by the baseline-repair pathway (name convention `worktree-agent-repair-*`) resolves through a mechanical file-overlap check ahead of this policy: no overlap plates an ordinary independent PR against main, small overlap (≤2 files, ≤50 lines) harvests onto the run branch instead of publishing, and larger overlap restacks with the repair as the base PR — falling back to the policy above for any other branch.[^6]

Before validation or publication, `/plate` inventories promised artifacts and durable
implementation learnings. It routes durable knowledge through the consumer repo's
hallouminate writer when available, otherwise uses the tracked ADR/domain-model fallback,
then reads every required output back and records `{target, backend, verified}`.[^3]
An unverified required write halts the transaction. Staging additionally sweeps
uncommitted `.hallouminate/wiki/` paths into the commit, so wiki writes made earlier in
the session ship with the publication instead of being stranded locally. For a stack, `/plate` selects and
creates or adopts provider lineage, then runs the write, validation, named-stage, commit,
and verification transaction separately for each layer before submitting the chain.[^5]
Shared durable writes live on the bottom/common branch or an explicit wiring branch.

## Alternatives

- **Keep commit, stacked PRs, and ordinary PR opening separate.** Rejected because the
  final write, validation, commit, and publication steps would still have split ownership.
- **Put everything in `/gh`.** Rejected because GitHub review, CI, issues, releases, and
  administration are unrelated to the local publication transaction.
- **Always ask single versus stacked.** Rejected because an explicit choice already
  resolves the decision, and asking about obviously cohesive work adds interruption
  without improving review structure.
- **Always infer topology.** Rejected because independently reviewable layers require
  user confirmation before branch mutation, and genuinely ambiguous work must not be
  classified silently.

## Consequences

The pipeline now ends at an explicit `/plate` phase, and every PR-opening caller shares
one durable-write and publication contract. Autonomous pipelines proceed directly for an
explicit choice or obviously cohesive single PR, but pause before mutation for a stack
recommendation or ambiguous shape. Commit-only calls and existing-PR updates avoid that
question.

## Amendment (2026-09-28): the `gh` CLI replaces the retired `/gh` skill

The `/gh` skill from skillz-that-grillz no longer exists. The boundary above does not
change. GitHub inspection, review, CI, merge, issue, release, and administration work
stays outside `/plate`. Agents do that work with the `gh` CLI directly. `/affinage` acts
on pull request feedback and CI failures, and `/age` owns review.[^7] The historical
text above keeps its `/gh` references as a record of the original decision.

## Amendment (2026-12-21): `/age` may post its report as pull request comments

`/age` stays local-only by default. Two opt-in flags, `--post-report` and
`--post-inline`, let one Age run post its finished report to a pull request that
already exists.[^11] The two flags are mutually exclusive. The boundary above does not
move: a review comment is review work, which this record already keeps outside `/plate`.

With a flag, `/age` may do exactly this, and only on the pull request whose committed
`base...head` diff it reviewed:

- `--post-report`: create or update one top-level conversation comment that holds the
  reader-facing report.
- `--post-inline`: create or update one inline review thread per finding that anchors
  to the diff, submit new threads in one review with the `COMMENT` event, resolve or
  reopen its own marked threads, and create or update one top-level summary comment.
- Read the pull request, its comments, and its review threads to find its own
  earlier output by marker.

The flags do not authorize any of the following:

- Stage, commit, or push.
- Open a pull request, or edit its title, body, base, labels, reviewers, or draft state.
- Create, sync, restack, or submit a stack.
- Submit an `APPROVE` or `REQUEST_CHANGES` review, merge, close, or queue a pull request.
- Edit or resolve a comment or thread without both the expected marker and verified authorship.
- Pass a comment flag to `/cure`, `/plate`, or a nested `/age` run.

The first three items stay with `/plate`. Its publication rules below govern code,
not comments. `--open-pr` and `--auto` do not authorize comments.

## Amendment (2026-12-24): one skill per loop dispatches `/plate`

PR #996 (`e153753d`) moved the approval to the start of the work. The user approves once,
before Cook builds, and that approval includes permission to open the pull request.[^8]
`/plate` still owns the transaction above. These rules now decide who starts it:

- Cook owns a build, Age owns a review that the user started, and Affinage owns pull
  request feedback. The owner dispatches `/plate` once, when its loop ends clean. Cure
  never publishes, except when the user picks **Plate it** in its `--safe` menu.[^8]
- Age publishes only when a Cure in its loop applied a fix, or when the user passed
  `--auto` or `--open-pr` or chose **Plate it**. A plain review that fixed nothing does not
  push the user's own work, even with an open pull request.[^9]
- Cook, Age, and Affinage run the wiki write-back before they dispatch `/plate`. A direct
  `/plate` has no such caller, so it reads the `durable_flags:` of the Cook and Age reports
  and records them itself.[^10]
- A stated limit, such as "no publication", always wins. `--safe` asks before publication.

The text above that says a pipeline pauses for a topology question is history. See
[[plate-publication-boundary-002]]. `/ultracook` now redirects to `/cook`.

Related: [[architecture]], [[workflow-invariants]].

[^1]: skills/plate/SKILL.md:93-147,172-202
[^2]: skills/plate/SKILL.md:33-104
[^3]: skills/plate/references/durable-writes.md:1-40
[^4]: skills/ultracook/SKILL.md:34-45,149-176
[^5]: skills/plate/SKILL.md:128-147
[^6]: skills/plate/SKILL.md § Repair-worktree topology; skills/cook/references/quality-gates.md § Repair pathway, Merge-time topology.
[^7]: skills/plate/SKILL.md § Routing guard; skills/plate/references/ordinary-pr.md § Metadata and lifecycle.
[^8]: skills/cheese/references/handoff-gate.md § One approval, before building.
[^9]: skills/age/references/handoff-detail.md § Publication.
[^10]: skills/plate/references/durable-writes.md § Inventory; skills/cure/references/post-pr-writeback.md.
[^11]: skills/age/SKILL.md § Inputs; skills/age/references/publication.md.
