---
name: age
description: >-
  Review a diff, PR, branch, or path across seventeen dimensions. Emit a severity-grouped findings report.
  Use when the user wants a code review. Trigger on "review this", "/age", "is this safe to merge", or "find bugs".
  Also trigger on "spot security issues", "check for slop", "review my PR", or "what's wrong with this code".
  Review every requested dimension. Review all seventeen dimensions by default.
  Do not apply fixes. Route them to /cure.
  Do not harden tests; route that work to /press.
license: MIT
metadata: {dispatches-agents: true}
---

# /age

## Choose the starting point

Read references directly by resolved path, once per needed section. Keep batches small enough to avoid truncation.
For the three tasks below, do only the requested setup and matching step. Read only the named sections. Stop before phase entry.

- **Worker assignment, not an invocation of `/age`:** follow `references/worker.md`. Return evidence or finding rows.
- **Plan only:** for a proposal, use [Advisory preview](references/fan-out.md#advisory-preview). Only run the router if the user asks for its plan.
  No packet, lock, dispatch, report or handoff.
- **Retry a report write only:** use the existing lock and writer failure. Follow `references/packet.md` § Late evidence.
  Preserve every input, even a duplicate receipt. Do not restart planning or dispatch.

For a new review, run the commands below in order, even for inline work.
Run each step as a separate, direct `python3` call with the resolved archive path written out. No aliases, wrappers or command variables. Confirm success before continuing.
Do not probe later commands (even with `--help`) or batch them with setup. A dispatch check needs a locked plan and actual observations.

## Phase entry

Run `python3 skills/age/scripts/age.pyz wheypoint-resolve --ref <slug>`.
`authoritative` uses the record; its `working_context` is the first batched `tilth_read`.
`not-found` proceeds cold; `legacy` shows its source and slug, then proceeds.
`gated`, `ambiguous`, and `error` stop and show the payload.
Show advisory `stale-commit` and `grounded-path-missing` findings.
Keep its `record.revision_id` as `<base>` ([§ Base revision](../cheese/references/handback-contract.md#base-revision)).

## Inputs

```text
/age [<ref-or-range>] [--scope <path>]... [--slug <slug>] [--effort quick|normal|deep] [--overall] [--full] [--safe] [--open-pr] [--auto] [--hard] [--html] [--post-report | --post-inline]
/age <slug> [--effort quick|normal|deep] [--overall] [--full] [--safe] [--open-pr] [--auto] [--hard] [--html] [--post-report | --post-inline]
```

Repeat `--scope <path>` for each reviewed path.
Use `<slug>` or `--slug`; otherwise use `slugify`. Pipelines pass their slug.
Before planning a repeat review, follow [Re-review](references/handoff-detail.md#re-review).

In conversation, summarize ten or more low findings unless `--full` is set.

`--safe` re-introduces cure selection.
`--open-pr` lets Age run `/plate` after a clean loop with no open PR or no applied fix. See `references/handoff-detail.md` § Publication.

After phase entry, use `.cheese/press/<slug>.md` (if present) as Press context.

Review the current working diff. For a `<ref-or-range>`, review that range instead.
With a comment flag, use only the pinned PR range from `references/publication.md`.
If the base branch is unclear, ask or use the repository's documented default.

`--auto` is the propagated autonomous-mode flag from `/cook --auto`.
It also gives Age the publication permission of `--open-pr`.
See `## Handoff` and `references/handoff-detail.md` § Auto mode for the cap rule and the full chain.

`handoff_context.wiki_hits` is optional routed input from `/cheese`.
Each hit carries `page`, `line`, and `why`.
Reuse each valid hit before you ground the review again.
Render the reused hits in `## Wiki context`.

`--hard` reaches `/plate`, which gives `/hard-cheese` the final verified artifact state before publication.
Age never fires the gate.

`--html` emits a static, offline HTML copy in the OS temporary directory.
Write the markdown first.
Then run `python3 skills/age/scripts/age.pyz html-report --report .cheese/age/<slug>.md --slug <slug>`.

`--post-report` and `--post-inline` are mutually exclusive.
For either flag, read `references/publication.md` before step 1 and run `publication-preflight` with the resolved slug and any `--html` flag.

Read [`../cheese/references/harness-portability.md`](../cheese/references/harness-portability.md) for helper resolution, sub-agent dispatch, GitHub operations, and handoff transitions.
Slash commands are host renderings, not the control model.

## Review effort and scope

Use `--effort quick|normal|deep`; the default is `normal`.
Use `--overall` for full subject fan-out across the review target.
`--full` still controls finding visibility, not review scope.

## Review dimensions

Review seventeen dimensions. Read a dimension's rubric file before grading it:
`references/dimension-correctness.md`, `references/dimension-security.md`, `references/dimension-encapsulation.md`, `references/dimension-spec.md`, `references/dimension-complexity.md`, `references/dimension-deslop.md`, `references/dimension-assertions.md`, `references/dimension-nih.md`, `references/dimension-efficiency.md`, `references/dimension-telemetry.md`, `references/dimension-conventions.md`, `references/dimension-altitude.md`, `references/dimension-reframe.md`, `references/dimension-tests.md`, `references/dimension-compat.md`, `references/dimension-scope.md`, `references/dimension-dependencies.md`.
Read `references/grading.md` and `references/dimensions.md` before grading a finding; they hold severity rules and the finding form.
Read `references/dimension-boundaries.md` before reconciling overlapping dimensions.
This workflow omits the git-history/precedent dimension.

## Flow

![The /age review flow](assets/review-flow.svg)

1. Identify the diff, scope, and relevant specification or issue.
   Read `references/fan-out.md` for the context checklist and deterministic planning contract.
   Read [scope interrogation](references/scope-interrogation.md) before collecting evidence. Ask the user only when missing intent changes a recommendation.
   Run static checks and prepare questions once. Use the supplied Affinage plan or run `python3 skills/age/scripts/age.pyz age-route <request.json>`.
   Finish writing the request, plan, instructions and packet. Then run `python3 skills/age/scripts/age.pyz review-lock --slug <slug>`.
   Only after the lock succeeds, dispatch `dispatch_batches` within the remaining user budget. Cover `inline_ids` yourself.
2. Gather evidence from the diff, touched files, tests, and callers/imports.
   Resolve the upstream report with `python3 skills/age/scripts/age.pyz artifact-path --phase press --slug <slug>`.
   Validate its preamble with `python3 skills/age/scripts/age.pyz read-handoff-slug --phase press --slug <slug>`.
   That command returns preamble fields only.
   Read the resolved file itself for the `## Review follow-ups` section and every unresolved item.
   Copy each unresolved item into a `## Press findings` sub-section.
   Keep the `artifact` and `baseline` values from that preamble for step 5.
   `/cure` reads only `.cheese/age/<slug>.md`.

If no press report exists but a cook handoff exists, record `press: skipped` (see `## Output`).
Print the warning at handoff.
If no cook artifact exists either, omit the marker and continue.
If `.cheese/glossary/<slug>.md` exists, read it to flag naming drift as a deslop finding.
3. Review every dimension.
   Omit empty dimensions. Report every defect, however minor. Verify after reconciliation.
   Check decision records. Cite a still-applicable accepted trade-off as context, not a finding. Do not reopen it.
   Do not raise a finding for a gate failure that matches the recorded `baseline:` block; report only new or changed failures.
   See [`../cook/references/quality-gates.md`](../cook/references/quality-gates.md).
4. Compute severity per finding.
   Group findings by severity (`## Blocker → ## High → ## Medium → ## Low`).
   Order findings by file within each severity group.
   Follow `references/fan-out.md` for verification and the deep-only gap sweep before writing.
   Now pipe the saved plan and actual first-pass observations as JSON to `python3 skills/age/scripts/age.pyz review-plan-check`.
   Use `{"plan": <full plan>, "observations": null}` if unobserved. Keep the result in memory, never in a separate receipt.
   Reconcile mismatches or report incomplete coverage before step 5.
5. Write all rows without preamble to `.cheese/age/<slug>-body.md`, even without `--full`.
   First or caller-owned: `python3 skills/age/scripts/age.pyz findings recommend --report .cheese/age/<slug>-body.md`.
   Age re-review: `findings recheck` with matching pick first. See `references/handoff-detail.md` § Re-review for both.
   Only the gated writer creates `.cheese/age/<slug>.md`. Pass `report_next` if present, else `next`.
   Prefix `--orientation` with `Review only:` only when the user explicitly limits the task to review or `handoff_context.review_only` is true.
   Pass step 2's upstream path as `<artifact>` (`""` if absent). Copy its baseline block; omit `--baseline` only if absent.
   Run `python3 skills/age/scripts/age.pyz write-handoff-artifact --phase age [--base <base>] --slug <slug> --status ok --next <next> --artifact "<artifact>" --orientation "<one-line orientation>" --durable-flags "<none | one line per flag>" --baseline "<baseline>" --grounded <path[#start-end]> --body-file ".cheese/age/<slug>-body.md"`.

   Print the path.
   For review only or explicit caller-owned review (no Age pick), return all rows and stop before any selection lock, `/cure`, write-back or `/plate`.
   Only a new packet for this slug permits recovery; follow `references/packet.md` § Late evidence.
   Other changes require a fresh review.
6. Hand off (see `## Handoff` below).

## Sub-agent fan-out

`/age` plans independent review subjects with the contextual age router (`src/easy_cheese/shared/fanout/age_route.py`).
Workers read `references/worker.md`, not this body.

Call each source-code backend through the shared [`code-intelligence-routing.md`](../cheese/references/code-intelligence-routing.md) contract.

## Output

Use [`../cheese/references/formatting.md`](../cheese/references/formatting.md) for house style and citation form.

The gated writer writes `.cheese/age/<slug>.md` with the minimum handoff slug at the top:
`status`, `next`, `artifact`, `durable_flags`, `baseline`, and one-line orientation, each from the step 5 command.
Read `references/report-example.md` § Body order first; it defines the section order and the full skeleton.

Grade per-finding `confidence:` per `references/dimensions.md` § Per-finding fields.
`--full` does not change cure selection.

Set `status: ok` when the review completes.
Set `status: halt: <reason>` when the review cannot reach evidence.
Follow the [handback contract](../cheese/references/handback-contract.md).
Keep every row. Set `next:` before filtering.
Set `durable_flags:` to `none` by default, as in cook's gate.
When the plan or host restricts coverage, record the actual restriction in `durable_flags` and `## Confidence`, not a size-only warning.
Record step 4's dispatch check in the report only, per `references/fan-out.md`.

Print `Age report: .cheese/age/<slug>.md`.
When `press: skipped` is set, print the following warning:
`Warning: no .cheese/press/<slug>.md. Re-run /cook or /press <slug>, or continue with /cure.`
When the user passes `--html`, print the HTML path that `html-report` returns.

Only with `--post-report` or `--post-inline`, follow `references/publication.md` before handoff.
If publication fails, stop here and preserve the local report.

## Handoff

**Pipeline:** culture → mold → cook (⇄ press) → **[age]** → cure → plate

Use step 5's `resolved_ids` for `all-medium, cheap` (medium up plus contained lows).
Never offer, ask about or dispatch `excluded_ids`, even after renumbering.

Hold choices, design changes, conflicts and `ask` rows until decided. Ask only on new holds (see `references/handoff-detail.md` § Held-out findings).

- **Clear pick** — Honor it even with `--safe`. “High only” includes blockers (`all-high`).
- **Empty** — Lock `none`, ask about new holds, print the path, and start no Cure. Keep `next:`.
- **`--safe`** — Render the [gate](../cheese/references/handoff-gate.md) with the eligible composite preselected.
- **Otherwise** — Announce the selection. Don't ask approval or suggest running `/cure`.

Lock per `references/handoff-detail.md` § Dispatch; the lock is the handoff gate. Start only its `dispatch`, plus forwarded flags, in the reply asking about holds.
After Cure returns, or when an empty selection starts no Cure, follow `references/handoff-detail.md` § Publication. After a stop or checkpoint choice, end.
Before source or test edits, load `/cure` via Skill or read installed `../cure/SKILL.md` if unavailable.

`--auto` floors never override picks.
Read `references/handoff-detail.md` § Auto mode before an `--auto` run.
That file also defines the no-chain override under `/cook`'s fan pathway.

## Rules

Review is not a verdict. Explain where to look and why.
Do not edit production files or start a `coder`; `/cure` applies each fix.
The review lock and the handoff gate enforce this rule.
Do not invent evidence. Cite files, diffs, commands, or unavailable-source notes.
Agree when the diff is fine. An empty dimension is a valid outcome, not a gap to fill.
Keep confidence qualitative (`certain | speculating | don't know`); never use a numeric score.
Do not add JSON sidecars or tag-anchored fix payloads, because `/cure` reads the markdown directly.

## References

- Read `references/worker.md` before reviewing a subject yourself.
- Read `references/packet.md` before assembling a fan-out context packet, and its § Evidence tools and fallbacks before gathering evidence.
- Read `references/sub-agent-gate.md` before a sub-agent dispatch.
- Read `references/handoff-detail.md` before the selection gate or a `/cure` dispatch.
- Read `references/voice.md` before writing the report.
- Read the applicable [Rust](references/deslop-rust.md), [TypeScript](references/deslop-typescript.md), [Python](references/deslop-python.md), [Shell](references/deslop-shell.md), or [Go](references/deslop-go.md) catalog before grading `deslop`.
- [`references/commands.md`](references/commands.md) is the generated command inventory.

## Agent resolution

Resolve every subject worker and fresh-context review through [`../cheese/references/agent-resolution.md`](../cheese/references/agent-resolution.md).

| Work | Preferred types | Permissions/isolation | Minimum power | Effort | Fallback |
| --- | --- | --- | --- | --- | --- |
| Review a diff or assigned subjects | reviewer | read-only, fresh-context | powerful | high | compatible reviewer, then general |
| Check bounded caller argument binding only | explorer | read-only, fresh-context | cheap | low | compatible reader, then inline |

Use the plan's `power` floor and assignment `effort` separately. A low effort does not select a cheaper model.

The report body carries the shared `agent_resolution` block under `## Agent resolution`.
