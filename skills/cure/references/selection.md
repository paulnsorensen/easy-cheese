# Selection gate

The default selection is the **recommended composite**: `all-medium, cheap`.
It includes medium and higher findings plus inexpensive contained low findings.
Apply it without a gate by default.

Without a lock, render the gate for `--safe`, structural or wide fixes, or conflicts.
Preselect the recommended composite, not an empty set.
Only unlocked `--auto --stake <floor>` replaces it (from `/cook --auto`; see § Auto-mode selection).

## Handoff from /age

When `/age` or `/affinage` selects findings, it dispatches `/cure <slug>`.
It passes this block with the invocation:

```yaml
handoff_context:
  source_skill: /age
  source_report: .cheese/age/<slug>.md
  selection: "all-high"
  resolved_ids: [1, 2]
  pick: "<pick>"  # /age only
  publisher: <the skill that publishes this loop>  # absent when Age owns the loop
```

Require `selection` and `resolved_ids` in context (no `--select`), plus Age's session-only `pick` for Age.
Locks override floors even for **Plate it**. Never reprompt, add IDs or treat a lock as dispute resolution.

## Review context

For Affinage's scoped command, `--safe` Review and automatic passes:
forward the latest Age pick verbatim when one exists. Never rebuild it.
Otherwise name the caller, confirm no Age pick was created, and pass the source report, selected ids, exclusions and holds.
Carry the cumulative Age budget and keep the two-space-indented `- dispute: <nonempty reason>` subline in any copy.
Match carry by verified finding identity, not by line alone. Halt on missing or ambiguous hold information or a missing, broken, ambiguous or stale required pick.
Review all rows. Preserve decisions and publisher. Cook phase-only workers return without dispatch.

## Render the selection list

With a slug, read `.cheese/age/<slug>.md`.
Render a numbered table by severity.
Use blocker, high, medium, then low order.

```text
| # | severity | confidence  | dim           | location                  | summary |
|---|----------|-------------|---------------|---------------------------|---------|
| 1 | blocker  | certain     | encapsulation | src/users/index.ts:42     | `index` re-exports `SqlPgUser` across slice boundary. |
| 2 | high     | certain     | security      | src/handler.ts:108        | Unvalidated path joined into fs.read. |
| 3 | medium   | speculating | complexity    | src/util.ts:200-240       | Function is 41 lines and 4 levels nested. |
| 4 | low      | certain     | conventions   | src/old.ts:55-60          | Export `_helper` violates the documented private naming rule. |
```

Without a slug, accept a findings list, Age path, CI summary, or scoped fix request.
Render the same table.

## Recognized selection verbs

```text
1,3,5         # specific item ids
1-3           # an inclusive range of item ids
all-blocker   # every blocker item
all-high      # every blocker or high item
all-medium    # every blocker, high, or medium item
cheap         # every contained-cost item
all           # every item; requires explicit input
none          # explicit opt-out
skip N        # remove item N from the application order
```

Interactive selectors use floor semantics.
`all-blocker` contains only blockers because blocker is the highest level.
`all-high` includes blockers and high findings.
`all-medium` includes blockers, high findings, and medium findings.
Combine `all-medium, cheap` to match the `medium+` automatic floor.

### Verb composition

Combine verbs with commas:

- `all-blocker, cheap` selects blockers and contained-cost findings.
- `all-high, 7` selects blocker and high findings plus item 7.
- `all-blocker, cheap, skip 4` selects the first two groups without item 4.

Remove duplicates when you apply the selection.
Apply `skip N` last.
Do not combine `all` or `none` with another verb.

Older reports can lack `fix-cost-now`.
For these reports, resolve `cheap` to the empty set.
Add one note to the Cure report.
Do not infer cost from missing data.

## Hard rules

- Use `all-medium, cheap` by default.
  Apply it without a gate unless a gate condition exists.
  At a rendered gate, bare return, `ok`, or `go` selects it.
- Require explicit input for `all`.
  The default excludes costly low findings.
- Lock the selection after the user or source skill selects it.
  Report new findings and let the user start another `/cure` run.
- Apply dispute exclusions after every expansion or lock. This includes defaults, floors, `all` and exact IDs.
  A bulk selection cannot resolve a dispute; require explicit resolution before eligibility.
  Keep disputed findings visible with their original severity, evidence and reason.
  With no eligible ids, do not dispatch a coder or edit files.

## Coder brief

Before dispatch or edits, pass comma-separated `resolved_ids`, not verbs.
Age: `python3 skills/cure/scripts/cure.pyz findings render-brief --report <path> --selection "<ids>" --pick "<pick>"`.
Halt on missing input or error. Never drop the pick. An empty brief starts no fix.

Non-Age only:

```text
python3 skills/cure/scripts/cure.pyz findings render-brief --report <path> --selection "<ids>"
```

The brief carries each finding's location, claim, `recommendation (locked)`, and `invariants` line.
The brief also carries each finding's `confidence:` tier; treat a `speculating` locked decision as provisional.
Give it to the repair agent verbatim.
The recommendation is the locked decision for that fix.
Keep every `invariants:` clause true while you edit.
Deviate only with a `### Deferred` entry that names why the recommendation is wrong or obsolete.
The taste test takes the same recommendation and invariants as its locked decision.
The Locked-decision lens halts on a silent substitution.

## After selection

For each selected finding:

1. Read the cited location again and confirm that the finding still applies.
2. Implement the locked recommendation per § Coder brief.
3. Apply a stale-safe edit that matches the read anchor.
4. Follow the [shared routing contract](../../cheese/references/code-intelligence-routing.md).
5. Run the narrowest test that proves the fix.
6. Continue to the next finding.

When a finding no longer applies, put it under `Skipped` with the reason.
Do not remove it silently.

## Auto-mode selection

When `/cure` receives `--auto --stake <floor>`, skip the list and user prompt.
Calculate the selection from the floor only without a lock.

Use these floors:

- `blocker` selects blocker findings.
- `high` selects blocker and high findings.
- `medium+` selects blocker, high, and medium findings.
  It also selects low findings with `fix-cost-now: contained`.
- `all` expands to every finding before dispute exclusion.

`/cook --auto` always passes `medium+`.
This floor matches the interactive `all-medium, cheap` selection.
Do not support a separate `--stake cheap` value.
Use an interactive composite to combine cheap findings with another floor.

Apply only the eligible selected findings, in order: blocker, high, medium, then low.
Within one severity, group findings by file to reduce repeated reads.
For each finding, follow `## After selection`.

When a fix breaks a passing test or project gate, revert that finding's edit.
Put it under `### Deferred` with the test name and failure summary.
Continue with the remaining findings.

When a finding no longer applies, put it under `### Skipped`.
After all findings, invoke `/age <slug> --scope <touched-path> --auto` directly (no handoff gate), except for Cook's no-chain workers.
Include § Review context.
Repeat `--scope` once for each touched path.
Age-owned: continue only when Age calls Cure.

For Affinage or standalone unlocked review, override `auto-mode.md` on the cap.
The caller of scoped Age continues Cure in the parent context. Affinage waits and owns publication.
The chain limits passes. Age neither starts nor counts them.

- Only a returned `next: cure` after pass one with eligible work permits pass two.
  Match decisions, not renumbered ids. Keep selections, exclusions and holds. Apply the same floor only to unlocked rows. Never relock or restart.
  No eligible work: surface holds and stop.
- At two passes report unresolved work and holds. Never run a third pass or claim clean with unresolved work.
- `next: done` returns control per `auto-mode.md` § End of the chain.

`--auto` is not an interactive verb.
If `/cure --auto` lacks `--stake`, return one error line.
Direct the user to `/cure <slug>`.
Do not prompt for a floor or fall back to interactive selection.

## Older report shape

Older Age reports can lack `severity`, `location`, `fix-cost-now`, and `fix-cost-later`.
When `severity` is absent, infer it from the section heading.
For example, `## High-stake findings` maps to `high`.
When `fix-cost-now` is absent, resolve `cheap` to the empty set.
Record each inference under `### Notes` in the Cure report.
Treat missing `confidence:` as unspecified.
Do not infer confidence or reject the report.
When `recommendation:` is absent, the brief shows `(none in report)`. Read the claim and location, choose the fix yourself, and record that choice under `### Applied`.
