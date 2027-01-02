---
name: cure
description: Apply selected fixes from an /age report, findings list, or CI failure. Run the project gates and return a verified result. Use when the user wants selected findings resolved. Do not use for review, test authoring, or publication.
license: MIT
metadata: {dispatches-agents: true}
---

# /cure

Use this skill after `/age`, failed validation, or a request to fix selected review findings.

## Phase entry

Run `python3 skills/cure/scripts/cure.pyz wheypoint-resolve --ref <slug>`.
`authoritative` uses the record; its `working_context` is the first batched `tilth_read`.
`not-found` proceeds cold; `legacy` shows its source and slug, then proceeds.
`gated`, `ambiguous`, and `error` stop and show the payload.
Show advisory `stale-commit` and `grounded-path-missing` findings.
Keep its `record.revision_id` as `<base>` ([§ Base revision](../cheese/references/handback-contract.md#base-revision)).

## Inputs

Accept an `/age` slug, a pasted findings list, a CI failure summary, or a scoped fix instruction.

After phase entry, `/cure <slug>` reads `.cheese/age/<slug>.md`.

Honor locks from `/age` and `/affinage` per `references/selection.md#handoff-from-age`.

For an older report that omits finding fields, read `references/selection.md` § Older report shape.

Optional flags:

- `--safe` — Restore selection unless locked, and the handoff gate.
- `--auto` — Use automatic mode from `/cook --auto`.
  Skip user selection.
  Require `--stake <floor>`.
- `--stake <floor>` — Set the severity floor for `--auto`.
  Accept `blocker`, `high`, `medium+`, or `all`.
  Ignore this flag without `--auto`.
- `--hard` — Return this flag to the skill that publishes. When the user started Cure, name `/plate --hard`.

Read `references/selection.md` for selection rules.

Read [`harness-portability.md`](../cheese/references/harness-portability.md) for portability rules.
Slash commands are host renderings, not the control model.

## Flow

1. **Load.** Use `handoff_context.source_report` when supplied, or `.cheese/age/<slug>.md` for a slug alone.
   Set `<read-path>` to this source. If the canonical `.cheese/age/<slug>.md` is the source and is missing locally, use the exact pin `recovered_artifacts["repo:.cheese/age/<slug>.md"]` from authoritative phase entry, if present.
   Never substitute a recovered path for a different explicit source.
   Confirm that `<read-path>` exists and belongs to the named `source_skill`.
   Stop with `status: halt: unreadable source report` when this check fails.
   Use `<read-path>` for every report read. Keep edits and `artifact:` relative to this checkout.
   Take the typed path only when the handoff also supplies a `CurdPlan`.
   Call `validate_curd_plan` on that plan.
   Stop before dispatch when the plan or its digest is invalid.
   Do not rebuild a plan from a legacy manifest.
   Take the report path in every other case.
2. **Select.** Keep locked ids even with `--safe` or `--auto`. Never reprompt.
   Otherwise expand the verb (`--auto --stake` floor or recommended composite):

   ```text
   python3 skills/cure/scripts/cure.pyz findings parse-selection --report <read-path> --selection "<verb>"
   ```

   Render the coder brief per `references/selection.md` § Coder brief.
   Age: check `resolved_ids` with `findings render-brief --report <read-path> --pick`. Keep the original pick. Halt on error or missing input before dispatch or edits.
3. **Apply.** Fix one logical group at a time.
   Implement each `recommendation:` as the locked decision; rebut only under `### Deferred`.
   Confirm each anchor with a fresh bounded read.
   The report path stops here and continues at step 4.
   The typed path also invokes `easy_cheese.shared.workflow.cure` with the validated plan.
   Add one `CureDiagnosisBinding` for each selected curd.
   Create each binding with `bind_diagnosis(plan, curd, diagnosis_result)`.
   Use only a confirmed `DiagnosisResult`.
   Point the binding to the exact plan and curd digest.
   Set `DiagnosisDisposition.CONFIRMED`.
   A plausible but unrelated diagnosis does not unlock Cure.
   `cure` resolves each `ArtifactRef` with `resolve_artifact`.
   It accepts only observation-only `CurdResultWriterView` output.
   It uses `normalize_agent_output` to finalize one `CurdResult` per selected curd.
   It also finalizes executor failures.
4. **Validate.** Run the narrowest test that proves each fix, then the relevant project gates: lint, type checks, and builds.
   When the handoff has a `baseline:` block, fix only new or changed failures.
   Identical baseline failures do not block a clean cure or trigger a halt.
5. **Taste-test behavioral fixes.** Run the fresh-context taste test before you write the handoff slug.
   Resolve the read-only `reviewer (taste-test)` phase agent through [`agent-resolution.md`](../cheese/references/agent-resolution.md).
   Request `default` minimum power and `medium` effort.
   Use the Cook review lenses over the cure diff.
   Reuse the step-2 rendered brief verbatim as the taste test's locked-decision block.
   Halt when fresh-context isolation is unavailable.
   Use an inline self-check only under the small-diff cost gate in [`tdd-loop.md`](../cook/references/tdd-loop.md).
   Skip this step for formatting, comments, imports, and logic-free renames.
   Send a `revise` verdict into one bounded correction pass.
   Stop for a human on a Locked-decision `halt`.
   A nested coder defers the authoritative review to the orchestrator.
6. **Correct the domain model.** Correct only terms that the Cook diff touches.
   Read `references/domain-model-correction.md` first.
   Do not reverse a canonical term that Mold locked.
7. **Hand off for review.** Recommend `/age <slug> --scope <touched-path>`.
   Repeat `--scope` once for each touched path.
   Always supply slug and `references/selection.md` § Review context.
   Forward `--hard` when the run has that flag.
   Do not duplicate the Age review inside Cure.
   A new Age report can start a new `/cure` run.
8. **Write the report.** Record changes, checks, deferred items, and residual risks.
   Put the handoff slug at the top of `.cheese/cure/<slug>.md`.
9. **Return.** Follow `## Handoff`. Cure never pushes. It starts `/plate` only when the user picks **Plate it**.

## Preferred tools and fallbacks

Route source work through [`code-intelligence-routing.md`](../cheese/references/code-intelligence-routing.md), and use its fallback when a preferred tool is absent.
Report the precision loss. Stop only when the fallback cannot support a safe fix.

## Validation

Record why an unavailable gate cannot run.
Do not declare readiness while selected findings remain unresolved.
Move a finding to Applied only after its proving test passes.

A **clean cure** has at least one applied fix, all gates pass, and no false-premise halt.
Identical `baseline:` failures do not count against green status.
Read [`quality-gates.md`](../cook/references/quality-gates.md).

The agent judges the gate values.
The CLI maps those values to a readiness verdict:

```text
python3 skills/cure/scripts/cure.pyz gates classify \
  --press-status <label> \
  [--hard-floor-met] [--has-open-level-1-or-2] [--has-open-level-3] [--has-open-level-4-or-5] [--any-spinning]
```

## Handoff slug

Write the report to `.cheese/cure/<slug>.md`.
Put this minimum handoff slug at the top:

```markdown
status: <canonical status field>
next: age | done
artifact: <path of the report that this run consumed>
baseline: none | <recorded baseline block copied from the upstream handoff — see ../cook/references/quality-gates.md>
<one-line orientation: what cure applied or deferred>
```

The handback contract defines the `status:` grammar.
`artifact:` names the source report that this run consumed.
Use `handoff_context.source_report`, or the resolved `.cheese/age/<slug>.md` path.

Write the report body to a separate file.
Then let the canonical writer create `.cheese/cure/<slug>.md` once, with every optional field that this run has.

```text
python3 skills/cure/scripts/cure.pyz write-handoff-artifact \
  --slug <slug> --status <status> --phase cure --next age [--base <base>] \
  --artifact <consumed-report-path> --orientation "<one-line orientation>" \
  --baseline "<copied baseline block>" --durable-flags "<one line per flag>" \
  --grounded <path[#start-end]> \
  --body-file <body-path> \
  --payload-schema https://schemas.easy-cheese.dev/curd-result
```

Use a second command for the terminal state.
Omit `--payload-schema`, because a terminal transition rejects a payload schema.

```text
python3 skills/cure/scripts/cure.pyz write-handoff-artifact \
  --slug <slug> --status <status> --phase cure --next done [--base <base>] \
  --artifact <consumed-report-path> --orientation "<one-line orientation>" \
  --baseline "<copied baseline block>" --grounded <path[#start-end]> \
  --body-file <body-path>
```

Omit `--baseline` and `--durable-flags` when this run has no such value.
`phase=cure` controls storage routing. `next` declares the following phase, and the writer validates that transition.

Use `status: ok` when at least one finding applies cleanly, or when no finding meets an unlocked `--auto` severity floor.
Use `status: halt: <reason>` when every selected fix fails evaluation or a project gate cannot pass.
Use `next: age` by default, because review follows.
Use `next: done` only for an interactive run without `--auto` when the user also declines review explicitly.
The caller of the chain enforces the two-cure-pass cap. See `references/selection.md` § Auto-mode selection.

## Output

Use [`formatting.md`](../cheese/references/formatting.md).
Below the slug, add the exact headings `### Applied`, `### Deferred`, `### Checks`, and `### Re-review`.
Bind `<slug>` to the stem of the consumed source report.
When `source_skill` is `/affinage`, end each result line with `[from-comment:<id>]`.
Include finding IDs, evidence, residual risk, and the next command, `/age <slug> --scope <touched-path>`.

## Handoff

**Pipeline:** culture → mold → cook (⇄ press) → age → **[cure]** → plate

Cure only applies fixes. It never publishes, even with an open PR. The one exception is the user's **Plate it** choice below.

- When a skill dispatched Cure, return the report path and the result to that skill.
  That skill owns the next review, the replies, and publication.
  With `--auto`, Cure itself runs the scoped `/age` before it returns. See `references/auto-mode.md`.
- When the user started Cure, end with the report.
  Name `/age <slug> --scope <touched-path>` as the next review.
  Add this line to the reply, unless the user picks **Plate it**: `Not published: /cure never publishes. Run /plate to publish.`
  With `--hard`, name `/plate --hard` in that line.
- When the cure is not clean, report the blocker and stop.

With `--safe`, use the shared [handoff gate](../cheese/references/handoff-gate.md) after a run that the user started.
Offer these choices:

- **Review the touched code.** Run `/age <slug> --scope <touched-path>` with step 7's context.
  Recommend this choice when fixes extend beyond the finding hunk.
  Set `source_skill: /cure`. When the review returns, show this menu again.
- **Plate it.** The user's choice starts `/plate [--hard]`, after the write-back in `references/post-pr-writeback.md`. Cure never starts it alone.
- **Checkpoint and stop.** Run `/wheypoint`.
- **Stop.** Dispatch nothing.

Preselect **Plate it** only when all selected fixes and gates pass.
Run the selected command immediately.

## Auto mode

Read `references/auto-mode.md` before auto mode.
It defines selection, validation, reversion, Age limits, flag forwarding, and Cook worker exceptions.

## Rules

- Use the recommended composite or the locked selection by default.
  `--safe` restores the gate unless locked.
  Pause for false premises, unresolved conflicts or undecided sprawling or structural fixes.
- Keep fixes within the selected findings.
  Do not fix failures identical to the baseline.
- Do not remove, skip, or weaken a test to make a fix pass. The test is the evidence that the fix works.
- Report failed and skipped checks, and report an unclean cure as unclean.
  Put reverted automatic findings under `### Deferred`.
- Stop before you apply a finding that rests on a false premise.
  Report why the Age claim is wrong or obsolete.
- Apply the shared voice rules from `../age/references/voice.md`.
  Lead with the applied changes, and mark residual risk as `certain | speculating | don't know`.
  Do not invent follow-up work for a correct diff.
- Before you claim `status: ok`, run the gate command again in the same turn and read its full output.
  State what the output shows. Do not use `should`, `probably`, or `I think` in completion claims.

## Discipline

Read `references/cure-discipline.md` before you apply any fix.
It defines the Iron Law, Red Flags, and rationalization table.

## Agent resolution

Resolve fix work through [`agent-resolution.md`](../cheese/references/agent-resolution.md).

| Work | Preferred types | Permissions/isolation | Minimum power | Effort | Fallback |
| --- | --- | --- | --- | --- | --- |
| Apply selected findings | coder | write, isolated worktree | default | high | compatible coder, then general |

The canonical Cure handoff includes the shared `agent_resolution` block.

See the generated command inventory in [`references/commands.md`](references/commands.md).
