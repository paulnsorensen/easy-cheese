# Review dimensions

This file holds what `/age` adds to the shared grading rules: its commands, the finding form, and its evidence sources.
Read `grading.md` in the same read call. It defines the severity tiers and formula, the location tiers, both fix costs, the use of static evidence, and the review procedures.

## Severity computation

Do not compute the formula of `grading.md` mentally. Run the `severity compute` command, which applies the `easy_cheese_review.severity` rubric:

```bash
python3 skills/age/scripts/age.pyz severity compute \
    --dimension <dim> --base <low|medium|high|blocker> \
    --location <class|module|cross-module|contract> \
    --fix-cost-later <contained|spreading|structural>
# -> blocker | high | medium | low
```

## Per-finding fields

Every finding carries these fields:

| Field | Values | Source |
| --- | --- | --- |
| `dimension` | correctness, security, encapsulation, spec, complexity, assertions, nih, efficiency, telemetry, conventions, altitude, reframe, tests, compat, scope, dependencies | reviewer-tagged |
| `severity` | `blocker / high / medium / low` | computed (command above) |
| `location` | `class / module / cross-module / contract` | reviewer-classified |
| `fix-cost-now` | `contained / moderate / sprawling` | bucketed from blast-radius count |
| `fix-cost-later` | `contained / spreading / structural` | reviewer-classified |
| `confidence` | `certain / speculating` | reviewer-assigned per the voice-kernel scale (`voice.md`); `don't know` findings are never emitted |
| `recommendation` | one-line action; `/cure` implements it as the locked fix decision | reviewer |
| `invariants` | optional `must-hold: <X>; must-not: <Y>`; add on `blocker` / `high` when the fix could break a neighbour | reviewer |

Use `certain` for direct evidence from a diff/code read or command output.
Use `speculating` for an inference from an indirect signal.
Do not ship a `don't know` grading as a finding row.
Gather the missing evidence. If you can name a failure scenario or a concrete design cost, keep the finding row with `confidence: speculating` when the evidence is indirect.
Use an open question only when you cannot establish safety and can name neither a failure scenario nor a concrete design cost.
Reserve `don't know` for the report-level `## Confidence` line.

## Finding form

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
The `evidence:` line is optional unless the finding is disputed. For a disputed finding, include at least one nonblank `evidence:` line that supports the claim. Place evidence before `invariants:`, because the parser appends unbulleted lines after `invariants:` to invariants.
The `invariants:` line is optional.
Add it to a `blocker` or `high` finding when the fix could break a neighbour.
`/cure` implements `recommendation:` as the locked fix decision and keeps every `invariants:` clause true.
Write both as concrete, checkable statements.

## Fix-cost-now

Pipe the raw file/module counts through the `severity bucket` command:

```bash
python3 skills/age/scripts/age.pyz severity bucket --files <N> [--modules <M>]
# -> contained | moderate | sprawling
```

Source priority for the raw count:

1. **`tilth_deps`** — primary. It returns the file set that needs changes.
2. **LSP `find-references` / `find-callers`** — fallback when tilth is unavailable.

**Worked recipe.** Start with a finding at `path:line`. Run `tilth_deps` on the containing file. Count distinct files in the imported-by set. Use the `<N> dependents` header count for `--files`. The `Used by` list reports one entry per call site. Several entries can identify one file, so raw entries overcount. Count distinct module roots for `--modules` as `grading.md` defines them. Then run `python3 skills/age/scripts/age.pyz severity bucket --files <N> --modules <M>`. If `tilth_deps` is unavailable, use LSP callers. Count distinct touched files and distinct module directories in the same way. This method keeps the buckets comparable.

## Evidence sources

These steps add `/age` sources to two rubrics.

**encapsulation** — Check import direction and crust integrity against [`../../cheese/references/sliced-bread.md`](../../cheese/references/sliced-bread.md), and flag a crust delta the spec's Placement block did not name.

**spec** — Search the durable spec corpus with `python3 skills/age/scripts/age.pyz artifact-path specs <slug>`. If the resolver is unavailable, use the legacy literal `.cheese/specs/<slug>.md`. See `../../cheese/references/formatting.md` § Corpus location. Never hardcode `.cheese/specs/`. Then search unresolved items in `.cheese/press/<slug>.md`. Next, search the PR body or linked issue with `gh pr view`. Finally, search a commit-message ticket ref. When no source resolves, grade `spec` `don't know`.
