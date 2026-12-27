# Review dimensions

Each dimension has its own rubric.

Each dimension answers **what kind of problem**. Severity answers **how bad this one is**. The two remain orthogonal.

## Severity vocabulary

Four tiers, in order:

```
blocker > high > medium > low
```

| Tier | Meaning |
| --- | --- |
| `blocker` | Do not merge when the contract breaks, exposure stays open, or data remains at risk |
| `high` | Fix before merge when the code risks an incident or rework |
| `medium` | Fix the real defect before the next release |
| `low` | Merge safely and fix the annoyance later |

## Severity computation

Compute each finding's severity. Do not declare it.
Start at the base tier. Then apply each bump in the order below.
Both bumps can apply to one finding. Cap the result at `blocker`.

1. **Base** — Use the dimension's per-tier rubric (see § Rubric files below).
2. **Location bump** — Add one tier when `location = contract` and the dimension is location-sensitive (see § Location sensitivity).
3. **Compounding bump** — Add one tier when `fix-cost-later = structural`.

Do not compute the formula mentally. Run the `severity compute` command, which applies the `easy_cheese_review.severity` rubric:

```bash
python3 skills/age/scripts/age.pyz severity compute \
    --dimension <dim> --base <low|medium|high|blocker> \
    --location <class|module|cross-module|contract> \
    --fix-cost-later <contained|spreading|structural>
# -> blocker | high | medium | low
```

A class-private encapsulation leak lands at `low`. The same leak at a slice's `index` re-export lands at `blocker` (base `high` → contract bump → structural fix-cost bump, capped).

## Per-finding fields

Every finding carries these fields:

| Field | Values | Source |
| --- | --- | --- |
| `dimension` | correctness, security, encapsulation, spec, complexity, deslop, assertions, nih, efficiency, telemetry, conventions, altitude, reframe, tests, compat, scope, dependencies | reviewer-tagged |
| `severity` | `blocker / high / medium / low` | computed (formula above) |
| `location` | `class / module / cross-module / contract` | reviewer-classified |
| `fix-cost-now` | `contained / moderate / sprawling` | bucketed from blast-radius count |
| `fix-cost-later` | `contained / spreading / structural` | reviewer-classified |
| `confidence` | `certain / speculating` | reviewer-assigned per the voice-kernel scale (`voice.md`); `don't know` findings are never emitted |
| `recommendation` | one-line action; `/cure` implements it as the locked fix decision | reviewer |
| `invariants` | optional `must-hold: <X>; must-not: <Y>`; add on `blocker` / `high` when the fix could break a neighbour | reviewer |

Use `certain` for direct evidence from a diff/code read or command output.
Use `speculating` for an inference from an indirect signal.
Do not ship a `don't know` grading as a finding row.
Gather the missing evidence or drop the claim.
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
The `evidence:` line is optional. Place it before `invariants:`, because the parser appends unbulleted lines after `invariants:` to invariants.
The `invariants:` line is optional.
Add it to a `blocker` or `high` finding when the fix could break a neighbour.
`/cure` implements `recommendation:` as the locked fix decision and keeps every `invariants:` clause true.
Write both as concrete, checkable statements.

## Location classification

| Tier | Definition |
| --- | --- |
| `class` | The scope stays inside one class / type / file's private scope. The caller graph stays inside the file. |
| `module` | The scope stays within one module / slice. Calls cross files but stay inside the slice's internal namespace. |
| `cross-module` | The caller reaches another module's internals and bypasses the public index/crust. |
| `contract` | The caller crosses an ingress/egress boundary, such as a public slice `index`, HTTP/RPC handler signature, DB schema, language-FFI boundary, plugin extension point, or published library API. |

In projects without an explicit public-index layer, classify a direct import of another file's internal function across a package boundary as `cross-module`. This includes flat scripts and packages without an `__init__` re-export surface. Classify CLI `argv` / stdin ingress as `contract`.

## Location sensitivity

Apply the `contract` bump only to dimensions where boundary position changes finding impact:

| Dimension | Contract bump? | Why |
| --- | --- | --- |
| correctness | yes | A contract bug reaches every consumer; an internal bug stays contained |
| security | yes | A tainted input crosses a trust boundary |
| encapsulation | yes | This dimension measures boundary integrity |
| spec | yes | Spec drift at the API surface contradicts the published contract |
| complexity | no | Complexity grades function/file shape, not boundary position |
| deslop | no | Dead code stays dead wherever it lives |
| assertions | no | Test quality does not change with SUT location |
| nih | yes | Reinvented primitives that cross the boundary cause more harm than internal helpers |
| efficiency | yes | A public handler on a hot path shows the typical blocker shape |
| telemetry | yes | A boundary outbound call with silent failure forms the canonical blocker |
| conventions | no | An explicit rule remains independently evidenced wherever it occurs; boundary position does not change the convention claim |
| altitude | no | Placement quality is graded from its symptom and concrete cost, not from API location alone |
| reframe | no | A reframe is graded by the complexity it deletes, not by API location |
| tests | no | A coverage gap is graded by the risk of the untested behavior; its rubric already names contract paths |
| compat | no | Every compat finding sits at a contract, so the base tier already grades the boundary; a bump would count it twice |
| scope | no | Scope grades how the change set is cut, not where the code lives |
| dependencies | no | The manifest is the boundary; the base tier already grades who installs the dependency |

## Fix-cost-now

> "How hard would it be to fix this *right now*?"

Count files in the proposed fix's blast radius. Do not bucket the count mentally. Pipe raw file/module counts through the `severity bucket` command:

```bash
python3 skills/age/scripts/age.pyz severity bucket --files <N> [--modules <M>]
# -> contained | moderate | sprawling
```

Source priority for the raw count:

1. **`tilth_deps`** — primary. It returns the file set that needs changes.
2. **LSP `find-references` / `find-callers`** — fallback when tilth is unavailable.

**Worked recipe.** Start with a finding at `path:line`. Run `tilth_deps` on the containing file. Count distinct files in the imported-by set. Use the `<N> dependents` header count for `--files`. The `Used by` list reports one entry per call site. Several entries can identify one file, so raw entries overcount. Use each logical package root to count distinct slice/module roots for `--modules`. For example, `src/easy_cheese/skills/melt` and `src/easy_cheese/skills/affinage` count as two modules. Do not count the shared `src/easy_cheese/skills` parent. Then run `python3 skills/age/scripts/age.pyz severity bucket --files <N> --modules <M>`. If `tilth_deps` is unavailable, use LSP callers. Count distinct touched files and distinct module directories in the same way. This method keeps the buckets comparable.

Report Fix-cost-now; do not bump severity with it. Severity selects fixes. Fix-cost-now explains effort and supports triage scheduling.

## Fix-cost-later (compounding)

> "How much harder does this get if we leave it?"

| Tier | Meaning |
| --- | --- |
| `contained` | Cost stays roughly fixed. A typo in a docstring takes the same effort in six months. |
| `spreading` | Cost grows linearly. New code extends the bad pattern; each new caller adds one unit of fix work. |
| `structural` | Cost grows non-linearly. Consumers harden against the current shape. They re-export types, calcify mocks, and build downstream APIs on the leak. Public-API leaks, DB-schema mistakes, and ingress-contract violations belong here. |

**Decision.** Mark `structural` when a consumer re-exports the changed symbol. Also mark `structural` when the fix touches a file outside the diff. Mark `spreading` when the fix stays local but the diff adds callers of the bad shape. Also mark `spreading` when multiple sites copy the pattern. Otherwise, mark `contained`. When two tiers apply, choose the higher tier.

The `structural` tag adds the compounding `+1` bump in the formula.
Use the tag to record that the repair cost grows over time.
Do not restate that cost as severity.

## Static evidence

A deterministic fact or an ast-grep hit can support a finding in any dimension. Cite it as the optional `- evidence:` sub-bullet of the form in § Finding form: `- evidence: static — <rule-or-fact> \`path:line\``. A hit is evidence to confirm or reject, never a finding by itself. Read the cited code before you emit the finding. When no static evidence is available, review every dimension from the diff and the source. Do not report the gap as a finding.

## Rubric files

Each dimension uses a base-severity table for each violation shape before modifiers. Apply location and compounding modifiers after the base tier. When more than one row of a rubric matches, the highest matching row wins.

Each dimension's rubric is `dimension-<name>.md` in this directory.
Read a rubric file before you grade a finding of that dimension.
`dimension-boundaries.md` owns the primary-dimension tiebreakers.
