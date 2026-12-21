# Worked report example

Read this with `SKILL.md § Output` for a concrete report skeleton.

## Body order

Write the body in this order.
Start with `# Age Report — <slug>`.
Add `## Orientation` with 1-2 sentences.
Then add `## Change inventory` with factual changes and unresolved scope questions before findings.
Cite requirements, user decisions, or demonstrated technical constraints for necessity.
Add `## Press findings` only when a press report exists.
Add `## Wiki context` only when hallouminate grounding returns a hit.
Add `## Agent resolution` after the severity sections.
Use the exact three-line form below for each finding.
`/cure` parses this form with `src/easy_cheese/shared/findings.py`.
A finding that drops the list marker or the location backticks is invisible to `/cure`.

```markdown
- **[<dim>:<sev>]** `path:line` — <claim>
  - location: <tier> · fix-cost-now: <tier> · fix-cost-later: <tier> · confidence: <tier>
  - recommendation: <action>
  - evidence: static — <rule-or-fact> `path:line`
  - invariants: must-hold: <X>; must-not: <Y>
```
For a `conventions` finding, state the exact rule, source, offending code, and correction. For an `altitude` finding, state the symptom, owner, better placement, and concrete cost; architecture preference alone is not a finding. For a `reframe` finding, state the incidental complexity, new model, deleted concepts, and preserved behavior; a change that only moves complexity is not a finding.
The `evidence:` line is optional. Place it before `invariants:`, because the parser appends unbulleted lines after `invariants:` to invariants.
The `invariants:` line is optional.
Add it to a `blocker` or `high` finding when the fix could break a neighbour.
`/cure` implements `recommendation:` as the locked fix decision and keeps every `invariants:` clause true.
Write both as concrete, checkable statements.

End with `## Confidence` and `## Next step`.
The worked instantiation and the full skeleton follow below.

Omit empty severity sections.
When ten or more `low` findings exist, keep every row in the canonical `## Low` section.
Collapse only the displayed summary to one line unless the user passes `--full`:

```markdown
*N low-severity findings. Re-run with `--full` (or `/age --full`) to display them.*
```

Do not pass a collapsed summary to `findings recommend` or the handoff writer.

```markdown
## Blocker
- **[encapsulation:blocker]** `src/users/index.ts:42` — `index` re-exports `SqlPgUser` (infra ORM type) across slice boundary. 3 consumer slices already import it.
  - location: contract · fix-cost-now: sprawling · fix-cost-later: structural · confidence: certain
  - recommendation: define `User` in the slice's public types, map at the boundary, deprecate the leaked export.
  - invariants: must-hold: `User` stays the only exported user type; must-not: touch the ORM mapping under `infra/`

## High
- **[security:high]** `src/api/admin/users.ts:55` — admin route accepts user-supplied filter without validation.
  - location: contract · fix-cost-now: contained · fix-cost-later: contained · confidence: certain
  - recommendation: validate against `AdminFilter` schema at boundary.

## Medium
- **[complexity:medium]** `src/utils/format.ts:200-240` — 60-line function, 5 params.
  - location: module · fix-cost-now: contained · fix-cost-later: contained · confidence: speculating
  - recommendation: extract `formatHeader` / `formatBody`.

- **[conventions:medium]** `src/config.py:12` — `os.environ["PORT"]` bypasses the repository rule: “Parse environment values with `ConfigValue` before use.”
  - location: module · fix-cost-now: contained · fix-cost-later: spreading · confidence: certain
  - recommendation: parse the value with `ConfigValue` before use, as `docs/configuration.md:18` requires.

- **[reframe:medium]** `src/export/csv.ts:30-88` — Incidental complexity: the new `isLegacy` flag adds four branches to `writeRow`; new model: map legacy rows to the current `Row` shape at load; deleted: the flag and its four branches; behavior preserved: the legacy fixtures in `tests/export/csv.test.ts` keep the same output.
  - location: module · fix-cost-now: moderate · fix-cost-later: spreading · confidence: speculating
  - recommendation: map legacy input to `Row` in `loadRows` so the `isLegacy` branches in `writeRow` disappear, after confirming no approved design requires the flag.

## Low
- **[deslop:low]** `src/utils/format.ts:18` — variable `data` shadows outer `data`.
  - location: class · fix-cost-now: contained · fix-cost-later: contained · confidence: certain
  - recommendation: rename to `lineItems`.

- **[altitude:low]** `src/utils/format.ts:24` — Symptom: `formatBody` repeats `formatHeader`'s argument list; owner: `formatHeader`; better placement: its sole caller; concrete cost: parameter changes require edits to both signatures.
  - location: module · fix-cost-now: contained · fix-cost-later: contained · confidence: speculating
  - recommendation: move the wrapper beside its sole caller after confirming the intended placement.

## Confidence
<`certain` | `speculating` | `don't know`> — <one-line justification including which evidence sources were unavailable>

## Next step
<when press was skipped, lead with>: Hardening was skipped for this diff — re-run `/cook` or `/press <slug>`, or continue reviewing as-is.
Auto-fixing the recommended set via `/cure`, minus held-out findings (or the selection prompt under `--safe`).
```

## Full skeleton (with placeholders)

The worked instantiation above renders only the severity sections. This is the complete report shape, handoff slug through `## Next step`, with every placeholder in context. Use the canonical `status:` grammar from the [handback contract](../../cheese/references/handback-contract.md):

```markdown
status: <canonical status field>
next: cure | done
artifact: <path-to-press-report-or-prior-cure-if-any>
durable_flags: none | <one line per flag: what durable knowledge changed -> target wiki page>
baseline: none | <recorded baseline block copied from the upstream handoff — see ../../cook/references/quality-gates.md>
<one-line orientation: what the diff does>

press: skipped

<!-- `press: skipped` is the first body line after the blank separator. Omit it entirely when a press report exists for this slug or no cook artifact does. -->

# Age Report — <slug>
## Orientation
<one or two factual sentences about what the diff does>

## Change inventory
<list factual changes by category with citations to requirements, user decisions, or demonstrated technical constraints.
Distinguish documented intent, inference, and unresolved scope questions.>

## Press findings
<omit this section when `.cheese/press/<slug>.md` does not exist.
When that report exists, copy each unresolved press item into one or two bullets.
`/cure` never reads the press report, so an item that is absent here never reaches `/cure`.
When the press report is absent and `.cheese/cook/<slug>.md` exists, omit this section.
Add `press: skipped` on the first body line instead.>

## Wiki context
<omit this section when hallouminate is absent.
Omit it when grounding returned no hit and `/cheese` routed no `wiki_hits`.
List one bullet for each consulted page: `<wiki page path>:<line>` — <one line on why it informed the review>.
The user reads this section to challenge what grounded the review.>

## Blocker
<one row per blocker, in the finding format above. Omit this section when no blocker exists.>

## High
<one row per high finding. Omit this section when no high finding exists.>

## Medium
<one row per medium finding. Omit this section when no medium finding exists.>

## Low
<one row per low finding, regardless of count. Omit this section when no low finding exists.>

## Agent resolution
<one bullet per resolved worker: role, selected type, effort, and `degraded: true` when a fallback ran.>
Record the plan path, `policy_version`, `input_digest`, planned assignment IDs, and `review-plan-check` status.
Include exactly one `dispatched: <n> workers, one message: <true|false>` line from actual execution observations.
Never replace observed counts with planned counts.
Use zero and false when no workers were dispatched.
Mark unavailable observations as `unobserved`, including unknown values on the dispatch line.
Self-reported observations remain unverified; a consistency check does not authenticate execution.
Record capability limits and skipped verification separately.
A sub-agent adds `verifier: skipped (sub-agent)` on its own line.

## Confidence
<`certain` | `speculating` | `don't know`> — <one line on the evidence, including each unavailable source>
<one bullet per escalated claim that the verifier could not settle, with the missing evidence>

## Next step
<when press was skipped, lead with>: Hardening was skipped for this diff. Re-run `/cook` or `/press <slug>`, or continue the review.
<when the plan has a non-null `degraded_reason`, or verification is recorded as unavailable or skipped>:
State that recorded reason and its effect on coverage.
Do not infer degradation from the surface score.
<then state the selection>: Fixing the recommended set through `/cure`, minus the held-out findings.
<then, for each held-out finding>: One question that asks for the user's decision.
<or, under `--safe`>: Rendering the selection prompt.
```

Read the worked instantiation above for the finding rows that these placeholders stand for.
