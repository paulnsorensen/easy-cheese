# Post-PR write-back

The skill that dispatches the final `/plate` reads this file and runs this write-back first.
That skill is Cook, Age, or Affinage.
Cure runs it only when the user picks **Plate it** in Cure's `--safe` menu. In every other run, Cure never publishes and never runs it.
When the user runs `/plate` directly, Plate records the flags itself. See `skills/plate/references/durable-writes.md` § Inventory.

`/plate` requires every durable write before its final gate and commit.
Give each written path to `/plate` for its artifact inventory.
Do not write a tracked file after `/plate` completes.

Record implementation facts that became known after Curdle.
This operation is the second wiki write point.
Curdle owns the design write point.

Record constraints found during `/cook`.
Record `/age` findings that changed the design.
Record domain terms that the diff introduced or changed.

## Candidates

Read `durable_flags:` from `.cheese/cook/<slug>.md` and `.cheese/age/<slug>.md`.
Treat each non-`none` entry as a candidate.
Also include new ADRs and domain model changes.
Upstream phases record flags only.
The skill that publishes is the wiki writer.

## Optional retrospective

Only on request, compare accepted findings from the supplied review records before write-back.
Group by root cause, not wording. Count each completed change once, even across review rounds.
Ignore rejected or unverified findings. Require two distinct changes with evidence of the same cause.

Propose a regression test for a behavior failure, lint for a mechanical violation, documentation for missing knowledge, or a routing eval for a workflow mistake.
Report the two evidence references, affected boundary, proposed owner and a check that rejects the old behavior.
For example, two missed retry risks warrant a paired routing eval: a private edit versus a retry edit of the same size.

Keep proposals in the reply, separate from durable facts. Do not change policy, add a guard, file an issue or block publication.
With no repeat, make no proposal.

## Writer

When Hallouminate is available, dispatch `/wiki-ingest` with the candidate list.
Tell it to record only facts that are new since Curdle.
Its routing and conflict rules prevent duplicate design facts.

When Hallouminate is unavailable, write `docs/adr/<slug>-NNN.md` and the domain model fallback.
Report that the write-back used files instead of the wiki.
Do not hide this fallback.
Read [`optional-plugins.md`](../../cheese/references/optional-plugins.md) for detection and fallback rules.

## Empty case

When all `durable_flags` are `none` or absent, check for new ADRs and domain changes.
When no candidate exists, report `no post-PR write-back candidates`.
Do not create an entry.
