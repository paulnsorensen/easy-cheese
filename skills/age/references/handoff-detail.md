# Handoff detail: held-out findings, selection gate, dispatch, auto mode

Read this before you hold out a finding, render the selection gate (`--safe`), or dispatch `/cure`.

**For review-only requests, stop before selection.** Honor the user's explicit limit or `handoff_context.review_only: true` even with `--auto`, `--safe`, or an open PR.
Write the full report per step 5. Keep `next:` based on the findings. `next: cure` recommends fixes but does not authorize them.
Skip the selection prompt, `findings parse-selection --lock` (even `none`), `/cure`, write-back, and `/plate`. Pasted commands cannot lift this limit.

## Held-out findings

The user owns intent and trade-offs (manifesto § 3).
These findings leave the automatic selection and wait for the user.

- **A choice.** The code and its docstring, spec, or caller disagree, and either side could be the intended behavior. Ask which behavior the user wants. Change neither side and withhold this finding from `/cure` until the user answers.
- **A design change.** The fix changes a stored format, a public contract, or stored data. Say plainly that the fix is a design change that needs the user's decision, and name its cost, such as a migration of the stored records. Send it to `/cure` only after the user decides to fix it.
- **An `ask` row.** Name the reason it is heavy and ask whether to fix it now.
- **A conflict.** Two findings recommend opposite fixes. Ask which one wins.

Ask one question per undecided finding in the reply that dispatches the rest.
A clear pick answers whether to fix a heavy row. Ask only for decisions still missing.
An answer to keep current behavior or decide later defers the finding.

Skips, deferrals and omissions last this session. Warn at most once, at selection.
Apply these exclusions after expanding any selection, including a floor or **Plate it**.

## Re-review

Before planning, identify the prior final and whether an Age pick or exclusions apply. Keep the requested target, explicit scope, and caller ownership.
For a validated `Review only: Recheck of <prior-slug>.` final, follow that slug to the pick-bound final and its exact pick. Never use the review-only copy as the prior report. Stop on uncertainty.

- **Independent review after a no-pick final.** Confirm that the prior validated `Review only:` review stopped before selection and that no pick or exclusions apply. A missing pick alone proves nothing.
  Keep the old report. Resolve a fresh unused slug at phase entry with its own base, not the old base. If the slug is pinned, ask for a distinct one and stop.
  This is a first review, not a recheck, a bare `--continue`, or a writer retry. Do not create a pick for the old report. Use the new request's normal selection rules.
- **Review-only recheck with a prior Age pick.** Keep the pick-bound final. Resolve a fresh unused output slug at phase entry with its own base, not the old base. If the slug is pinned, ask for a distinct one and stop.
  Recheck the new body against the pick-bound final as below. Start the new final's orientation with `Review only: Recheck of <prior-slug>.` using the pick-bound slug.
  Write it as a first write without a replacement carry. Return all rows without locking a selection.
- **Ordinary replacement with a prior Age pick.** Recheck against the pick-bound final and its exact pick.
  Plan and write under that final's slug. Use the base resolved for that slug, not for a review-only copy. Keep the normal selection and hold rules.

Caller-owned: require explicit confirmation of no Age pick. Review all rows. Return with selections, exclusions, holds and publisher unchanged.
Prefix only the writer with `EASY_CHEESE_AGE_CALLER=<owner>`: `cook-fan` (phase-only, not linear Age), `affinage` or `unlocked-cure` (standalone).
Never infer ownership from a missing, broken, ambiguous or stale pick.

Age re-review: check the pick-bound final and exact pick before writing the new final. Here `api` is the pick-bound slug and `<slug>` is the output slug:

```
python3 skills/age/scripts/age.pyz findings recheck --previous .cheese/age/api.md --report .cheese/age/<slug>-body.md --prior "<pick>" --json
```

Reuse dimension and exact claim for verified repeats. Update lines, severity and `evidence:` separately.
Add `--same 3:1,5:2` (old:new) only for verified rewordings at identical file, lines and dimension.
Never guess by site or fix. Changed facts, numbers, identifiers or negation are distinct.
For `unmatched_exclusions`, check unmatched `new_ids` for rewordings. Rerun with verified links.
If a known exclusion has no row to link after a gap, stop before recommending or dispatching. New defects remain eligible.
Stop on lock mismatch, ambiguity or error. Never fall back to `recommend`.

List each `excluded_ids` row once as `not selected (user's decision)`. For dispatch use filtered `next`, `resolved_ids`, `ask`.
For a replacement only, prefix the writer with `EASY_CHEESE_AGE_RECHECK="<carry>"`. Add `--prior "<carry>"` to `render-table` and `parse-selection --lock` on that final.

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
- **Fix everything** — use `all` for every finding, regardless of severity.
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
- Later answer, same report: add `--prior "<pick>"`. Select accepted ids with `--defer none` or defer with `--selection none --defer "<ids>"`.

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
Empty: ask about new holds, print the path, and start no Cure. Then follow § Publication.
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
  Publish the terminal age report only with `next: done`, or when the user deferred every remaining finding.
  Otherwise treat `next: cure` or a missing `next` as a halt. Do not publish.
  Dispatch each parallel work unit as a top-level fresh-context reviewer.
  Dispatch the post-merge review the same way.
  Never dispatch either one as a nested inline self-review.
  Record the plan identity and observed `dispatched: <n> workers, one message: <true|false>` under `## Agent resolution`.
  Use zero and false for inline or sub-agent execution; never substitute the planned worker count.
  Missing host observations remain unobserved; self-reported observations remain unverified.
  A sub-agent records `verifier: skipped (sub-agent)` separately.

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
