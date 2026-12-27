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

## Repeated failures and temporary guidance

For a suspected repeat, compare the flag with an earlier incident. Cite both
failures and the consequence. Verify the same cause and scope, not just the
same symptom. Two import timeouts from a bad endpoint and a slow disk are
not a repeat. Leave ordinary facts on the normal writer path.

For a material repeat, check what the implementer actually saw. If the evidence
cannot distinguish these causes, say so rather than guessing:

- Missed lookup: the applicable rule never reached the decision. Point the caller to its owner.
- Wrong scope or stale premise: the rule did not fit. Identify the condition that differs.
- Contradictory example: the worked example led away from the rule. Point out the conflict.
- Ineffective reminder: the right rule was visible and applicable but did not prevent the failure.

Prefer consolidating conflicting or scattered guidance at its existing owner.
Next prefer an existing reproducible check that catches the failure. If none
fits, suggest a narrow standard for the affected path. Keep only the rationale
those measures cannot express. Recommend changes for review; do not change
guards, promote advice to policy, or delete guidance. If nothing new would
help, write nothing for the repeat.

For temporary advice, record why the workaround exists, where it applies,
and what observable result would retire it. For example, keep the reason
for a retry shim while the client still calls it, even if the upstream issue
closed. Recommend retirement when the call is gone and the original timeout
case passes without the shim. If required tracker evidence is unavailable,
leave retirement unresolved. Send only new durable facts to the writer.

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
