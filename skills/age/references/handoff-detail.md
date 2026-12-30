# Handoff detail: held-out findings, selection gate, dispatch, auto mode

Read this before you hold out a finding, render the selection gate (`--safe`), or dispatch `/cure`.

## Held-out findings

The user owns intent and trade-offs (manifesto § 3).
These findings leave the automatic selection and wait for the user.

- **A choice.** The code and its docstring, spec, or caller disagree, and either side could be the intended behavior. Ask which behavior the user wants. Change neither side and withhold this finding from `/cure` until the user answers.
- **A design change.** The fix changes a stored format, a public contract, or stored data. Say plainly that the fix is a design change that needs the user's decision, and name its cost, such as a migration of the stored records. Send it to `/cure` only after the user decides to fix it.
- **An `ask` row.** Name the reason it is heavy and ask whether to fix it now.
- **A conflict.** Two findings recommend opposite fixes. Ask which one wins.
- **A dispute.** The claim or severity is consequential and unresolved. Preserve its severity, required evidence and two-space-indented `- dispute: <nonempty reason>` subline. Ask for explicit resolution, not permission to fix a bulk set.

Ask one question per undecided finding in the reply that dispatches the rest.
A clear pick answers whether to fix a heavy row. It never resolves a dispute. Ask only for decisions still missing.
An answer to keep current behavior or decide later defers the finding.

Skips, deferrals and omissions last this session. Warn at most once, at selection.
Apply exclusions after expanding every selection, including explicit IDs, floors, `all` and **Plate it**. Retain eligible unrelated rows. Never present `held_ids` as eligible.

## Re-review

Caller-owned: require explicit confirmation of no Age pick and return all rows with their holds. Keep user selections, exclusions and publisher unchanged.
Before replacing a prior report with disputes, run the recheck below with `--caller-owned` in place of `--prior "<pick>"`. Prefix only the writer with `EASY_CHEESE_AGE_CALLER=<owner>` and, when rechecking, `EASY_CHEESE_AGE_RECHECK="<carry>"`. Owners are `cook-fan` (phase only), `affinage` or `unlocked-cure` (standalone).
Never infer ownership from a missing, broken, ambiguous or stale pick.

Age re-review: check the last final and exact pick before replacement (slug `api`):

```
python3 skills/age/scripts/age.pyz findings recheck --previous .cheese/age/api.md --report .cheese/age/api-body.md --prior "<pick>" --json
```

Reuse dimension and exact claim for verified repeats. Add new evidence when it supports the claim. Change severity or replace supporting evidence only after the dispute is resolved, or when there is no unresolved dispute.
Add `--same 3:1,5:2` (old:new) only for verified rewordings at identical file, lines and dimension. Do not reword an unresolved disputed claim, even with `--same`.
Never guess by site or fix. Changed facts, numbers, identifiers or negation are distinct.
Carry the exact dispute reason, original severity and supporting evidence on the verified repeat. Stop on a missing or altered hold or ambiguous link, not just a lock error. Only explicit resolution permits `--resolve-disputes <old-ids>` on recheck (for example `--resolve-disputes 3,5`). Never guess identity from location or treat a bulk pick as a resolution.
For `unmatched_exclusions`, check unmatched `new_ids` for rewordings. Rerun with verified links.
If a known exclusion has no row to link after a gap, stop before recommending or dispatching. New defects remain eligible.
Stop on lock mismatch, ambiguity or error. Never fall back to `recommend`.
A legacy pick works on its original report only. Run recheck with that report and pick before continuing on a changed report. Regenerate a legacy carry with recheck before using it.

List each `excluded_ids` row once as `not selected (user's decision)`. For dispatch use filtered `next`, `resolved_ids`, `ask`.
Prefix only the writer with `EASY_CHEESE_AGE_RECHECK="<carry>"`. Add `--prior "<carry>"` to `render-table` and `parse-selection --lock` on the final.

## Selection gate (`--safe`)

A clear pick answers the [gate](../../cheese/references/handoff-gate.md). Otherwise offer in order:

1. Render the numbered selection table:

   ```
   python3 skills/age/scripts/age.pyz findings render-table --report .cheese/age/<slug>.md
   ```

   Mark any sprawling/structural-fix row as *heavy*.
2. Ask which findings to cure.
Lead with the action, then the verb:
- **Fix mediums-and-above plus cheap lows** *(recommended)* — equivalent to `all-medium, cheap`.
  Fix cheap lows now to avoid higher costs. Omit sprawling/structural lows.
- **Fix everything eligible** — use `all` regardless of severity. Disputed rows remain held.
- **Fix medium-severity and above** — use `all-medium`.
  This option uses the medium severity floor of the recommended composite.
  It excludes the cheap-lows union.
  Add `cheap` to include contained-fix lows and use the recommended composite.
- **Fix high-severity findings and blockers** — use `all-high`.
  This option floors at high and includes every blocker.
- **Fix blockers only** *(strict)* — use `all-blocker`.
  Land only the must-fix blockers.
  Defer the rest to a follow-up.

Offer the non-floor and standard-tail options last.
- **Pick findings to fix** — accept a free-text reply using the verbs from `../../cure/references/selection.md`.
- **Plate it** — apply the recommended composite via `/cure <slug> --auto --stake medium+`.
  Then publish per § Publication, with a new PR allowed.
  Carry `--hard`.
- **Checkpoint & stop** — run `/wheypoint` to write a resumable handoff and pause instead of curing now.
- **Stop — leave the report for later** — use `none`.

Keep all four floors in order. Empty floor or composite: report no matches (`none`).

## Dispatch

On the final report:

```
python3 skills/age/scripts/age.pyz findings parse-selection --report .cheese/age/<slug>.md --selection "<verb>" --lock --json
```

- User pick: lock the verb without `--defer`. Omissions stay excluded. For pending decisions relock eligible ids with `--prior "<pick>" --selection "<ids>" --defer none`.
- Automatic (also **Plate it**): select eligible ids minus holds. Use `--defer "<ids>"` for explicit skips/deferrals only, else `--defer none`. Unanswered holds alone: `--selection none --defer none`.
- Later selection or deferral, same report: add `--prior "<pick>"`. Select eligible accepted IDs with `--defer none` or defer with `--selection none --defer "<ids>"`. An explicit dispute resolution requires a recheck with `--resolve-disputes <old-ids>` and a rewritten final report before you lock a new selection.

Use comma-separated ids or `none` per list, including `--selection none` if empty. Keep every `pick` and `carry` verbatim in session even on stop. Never display, save or rebuild them. Halt on missing context, ambiguity or error.
Pass only the final lock. It overrides floors. After filtering holds, `selection` lists the numeric `resolved_ids`.

The lock is the gated step of the handoff. It refuses when Age started a `coder` after the review lock, and the report writer refuses for the same reason.
It returns a `handoff_gate` record in the shape of the shared [gate](../../cheese/references/handoff-gate.md).
The pick answers that gate, so ask nothing: start the `dispatch` of its `recommended` option with that option's `context`.
The `stop` option starts no skill. Never start `/cure` without a granted lock.

For nonempty ids load Cure before edits per `SKILL.md` § Handoff.
Dispatch `/cure <slug> [--safe] [--hard]` now with context, not selection flags:

```yaml
handoff_context:
  source_skill: /age
  source_report: .cheese/age/<slug>.md
  selection: "<selection>"
  resolved_ids: [<numeric ids>]
  pick: "<pick>"
  publisher: <copied from the incoming context; omit when absent>
```

Age's lock forbids inline edits. End at the report.
Cure verifies ids (not verbs) with `findings render-brief --pick` without prompting, applies, validates and returns.
Keep recommendations and invariants in the report only.
Stop: print the path and dispatch nothing.
Empty: ask about new holds, print the path, and start no Cure. A held-only `next: done` means no eligible fix, not a clean review. Then follow § Publication.
Forward applicable `--safe` and `--hard`. For `--auto` see below.

## Publication

Age publishes only for a loop that it owns. `handoff_context.publisher` names the owner:

- When it names another skill, return control to that skill. Cook, Affinage, and the fan pathway own their loops.
- When `handoff_context.source_skill` is `/cure`, return the report to Cure. A re-review that Cure started never publishes.
- Otherwise, without `publisher`, Age owns the loop, because the user started the review: with `/age`, through `/cheese`, through a manual `/press`, or with a menu choice.
- A phase-only worker never publishes.

For an owned loop, publish when the last Age reports `next: done` with no open hold, or when the user deferred every remaining finding.
After a Cure that applied a fix, run the scoped re-review first. Its report is the last Age.
Run at most two Cure passes. When eligible findings remain after the last review, report them and do not publish.

Publish only when a Cure in this loop applied a fix, or when the user passed `--auto` or `--open-pr` or chose **Plate it**.
A plain review that fixed nothing leaves uncommitted work and unpushed commits alone, even with an open PR.
It reports `not published: this review applied no fix — pass --open-pr or run /plate`.

- With an open PR, run the write-back in [`post-pr-writeback.md`](../../cure/references/post-pr-writeback.md), then dispatch `/plate [--hard]` once.
- With no open PR, do the same only with `--open-pr`, `--auto`, or the **Plate it** choice. `/plate` decides the topology without asking the user.
  Otherwise leave the remote unchanged and report `no open PR — pass --open-pr or run /plate`.
- With `--safe`, ask through the handoff gate before `/plate`, unless the user already chose **Plate it**.
- Do not dispatch `/plate` when nothing is unpublished, a rule above is not met, the cure is not clean, or the user limited the run.
  Report the reason.

## Within cook's own fan pathway

`/cook` owns the fan pathway. See `../../cook/SKILL.md § Fan pathway`.
`/ultracook` is retired. A host that still routes `/ultracook` resolves it to `/cook`.
The no-chain override below applies to both names.
The pathway starts age as a fresh-context sub-agent and owns the chain.
Follow the no-chain isolation directive:

- Write `.cheese/age/<slug>.md` with the handoff slug at the top.
  Stop after writing it.
  Do not invoke `/cure <slug> --auto --stake medium+` from inside the sub-agent.
- Set `next:` from what you observe on this run.
  Do not infer it from the chain position.
  Use step 5's caller-owned route without a pick.
  The rule is the same `all-medium, cheap` composite that `/cure --stake medium+` applies.
- The orchestrator owns the limit on cure passes. See [`fan-pathway.md`](../../cook/references/fan-pathway.md).
  Age counts no passes. `## Auto mode` below states the same rule.
  Publish the terminal Age report only with `next: done` and no unresolved holds, or when the user deferred every remaining finding. Do not publish on `next: cure`, a missing `next`, or an unresolved dispute.
  Start parallel work-unit and post-merge reviews as fresh-context Age coordinators, not nested inline self-reviews. Their independent readers follow the host and budget constraints in `fan-out.md`.

Record plan identity and actual observations under `## Agent resolution`. Use zero and false only when zero starts are known.
Unknown or self-reported observations are not verified. Report unmet independence instead of clearing it.

## Auto mode

When the caller passes `--auto`, follow these rules.

- Skip the selection gate above.
- Report the result of this run only.
  Age counts no cure passes and holds no pass state.
  In Cook's chain, Cook owns the two-pass cap. See [`auto-mode.md`](../../cook/references/auto-mode.md) § Cap enforcement.
  In a loop that the user started, the session that runs the loop counts the passes.
  See `../../cure/references/selection.md` § Auto-mode selection.
- For a nonempty eligible selection follow § Dispatch with `/cure <slug> --auto --stake medium+`.
  Forward `--hard` when it is in scope.
- No eligible ids: lock `none` per § Dispatch, ask about new holds, print the path, and start no Cure. Then follow § Publication.
  Say "auto chain clean" only when there are no findings.

### Auto mode inside the cook fan pathway

Read `## Within cook's own fan pathway` above for the no-chain isolation directive.
Follow that directive before you write the report.
