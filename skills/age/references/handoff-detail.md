# Handoff detail: held-out findings, selection gate, dispatch, auto mode

Read this before you hold out a finding, render the selection gate (`--safe`), or dispatch `/cure`.

## Held-out findings

The user owns intent and trade-offs (manifesto § 3).
These findings leave the automatic selection and wait for the user.

- **A choice.** The code and its docstring, spec, or caller disagree, and either side could be the intended behavior. Ask which behavior the user wants. Change neither side and send nothing to `/cure` until the user answers.
- **A design change.** The fix changes a stored format, a public contract, or stored data. Say plainly that the fix is a design change that needs the user's decision, and name its cost, such as a migration of the stored records. Send it to `/cure` only after the user decides to fix it.
- **An `ask` row.** `findings recommend` marks it heavy. Name the reason and ask whether to fix it now.
- **A conflict.** Two findings recommend opposite fixes. Ask which one wins.

Ask one question per undecided finding in the reply that dispatches the rest.
A clear pick answers whether to fix a heavy row. Ask only for decisions still missing.
An answer to keep current behavior or decide later defers the finding.

A skip, deferral or omission from a pick lasts this session. Warn at most once, at the pick.
Before overwriting a report, compare the findings with earlier claims in this session.
For the same verified defect, reuse its dimension and exact claim. Update line numbers, severity and `evidence:` separately.
Never reuse a claim for changed facts, numbers, identifiers or negation, even at the same site with the same fix.
If the match is ambiguous, stop. The CLI recognizes limited measurement rewrites, not arbitrary paraphrases.

On re-review, pass the latest `--prior "<pick>"` to `findings recommend`, `render-table` and `parse-selection`.
Use this review's `excluded_ids`, matched by dimension, file and claim, not old ids.
List each once as `not selected (user's decision)`. Never recommend, ask about or dispatch it.
Recommend and ask only about new findings. Dispatch from filtered `next` and `resolved_ids`. Only the writer uses `report_next`.
If nothing remains, print the path and stop.

## Selection gate (`--safe`)

A clear pick answers the gate. Otherwise use the [shared gate](../../cheese/references/handoff-gate.md): finding selection first, then **Plate it**, **Checkpoint & stop**, **Stop**.

1. Render the numbered selection table:

   ```
   python3 skills/age/scripts/age.pyz findings render-table --report .cheese/age/<slug>.md
   ```

   Mark any sprawling/structural-fix row as *heavy*.
2. Ask which findings to cure.
Lead each option with the verb that describes what the user wants to *do* next.
Use the underlying selection verb as the backing detail.
Lead with the recommended composite.
Then present the same four severity-floor options below it.
Keep the options in the same most-inclusive-to-least order.
This order keeps the gate predictable across every run:
- **Fix mediums-and-above plus cheap lows** *(recommended)* — equivalent to `all-medium, cheap`.
  `findings recommend` resolves this composite; see **Take the recommended set** in `SKILL.md § Handoff`.
  Cheap lows are small, valid nits that cost less to fix now than to defer.
  Leave sprawling/structural lows out.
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
- **Plate it** — apply the recommended composite via `/cure <slug> --auto --open-pr --stake medium+`.
  Terminal `/plate` resolves topology and publishes.
  Carry `--hard`.
- **Checkpoint & stop** — run `/wheypoint` to write a resumable handoff and pause instead of curing now.
- **Stop — leave the report for later** — use `none`.

Keep all four floors in order even for empty bands. An empty floor or composite means `none`: report no matches.

## Dispatch

At the pick, run on the final report (add `--prior` as above):

```
python3 skills/age/scripts/age.pyz findings parse-selection --report .cheese/age/<slug>.md --selection "<verb>" --lock --json
```

For a user pick, use the verb directly (`all-high` for high and blockers only). Do not add `--defer`: every omission stays out.
For automatic dispatch, pass the recommended ids minus holds as `--selection` and only user skips or deferrals as `--defer "<ids>"`.
Use comma-separated ids or `none` for each. Pass `--defer none` if no user deferrals exist. Unanswered holds are not deferrals.
Record later deferrals against the same report with `--prior "<pick>" --selection none --defer "<ids>"`.
Keep the returned `pick` verbatim in session context even for no action. Never show it to the user or save it to a file.
Stop on missing context, ambiguity or error. Never guess or rebuild a pick.

For nonempty `resolved_ids`, load `/cure` with the Skill tool before any source or test edit.
If unavailable, read the installed sibling `../cure/SKILL.md` relative to Age's skill directory.
Dispatch `/cure <slug> [--safe] [--open-pr] [--hard]` immediately with the returned fields in context, not flags:

```yaml
handoff_context:
  source_skill: /age
  source_report: .cheese/age/<slug>.md
  selection: "<selection>"
  resolved_ids: [<numeric ids>]
  pick: "<pick>"
```

Never edit source or tests in Age. End Age after the report. Its step 1 lock rejects inline edits.
Cure checks the report and numeric ids, not the verb, with `findings render-brief --pick` without another prompt.
Cure owns the apply / validate / push loop.
Leave locked recommendations and optional invariants in the report, not context.
On Stop or empty ids, print the path and exit without dispatch.
Forward `--safe`, `--open-pr` and `--hard` when in scope. For `--auto`, use the floor and chain below.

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
  Take `next` from `findings recommend`; the writer refuses any other value.
  The rule is the same `all-medium, cheap` composite that `/cure --stake medium+` applies.
- The fixed chain length of the fan pathway enforces the two-cure-pass cap.
  Age counts no passes. `## Auto mode` below states the same rule.
  Publish the terminal age report only with `next: done`.
  Treat `next: cure` or a missing `next` as a halt. Do not publish.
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
  `/cook`'s phase table owns the two-pass cap through its fixed chain length.
  See `../../cook/references/auto-mode.md`.
- For a nonempty recommendation follow § Dispatch with `/cure <slug> --auto --stake medium+`.
  Forward `--open-pr` and `--hard` when they are in scope.
- If the recommended set is empty, stop the chain.
  Print a one-line "auto chain clean" note and the report path.

### Auto mode inside the cook fan pathway

Read `## Within cook's own fan pathway` above for the no-chain isolation directive.
Follow that directive before you write the report.
