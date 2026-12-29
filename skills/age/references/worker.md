# Dispatched reviewer

Read this file when the router assigned you a subject, or another agent dispatched you with a review brief.
For a binding-only brief, follow the next paragraph and stop. Otherwise read `grading.md`, `dimensions.md`, and each applicable rubric in one call.
Do not load the `/age` skill body.
The coordinator owns the flow, reconciliation, the canonical report, and the handoff.

For a binding-only brief, check only the named callers against the changed signature.
Return the receiver, arguments, source locations and unknown dynamic keys. Never infer a safe binding from missing data.
The coordinator resolves ambiguity and grades the evidence. Do not grade, edit, broaden the review or dispatch more workers.

## Subject procedures

| Subject | Investigation |
| --- | --- |
| `changed-behavior` | Read hunks and enclosing functions; check inputs, state, timing, errors, language pitfalls, wrappers, and silent failure paths |
| `removed-behavior` | Name what each removed protection enforced and locate its replacement; include guards, validation, error paths, tests, and invariants |
| `caller-impact` | Trace changed preconditions, return shapes, exceptions, ordering, callers, and callees |
| `security` | Inspect the relevant trust boundaries, permissions, secrets, hostile inputs, and dangerous operations |
| `spec-tests` | Compare behavior with requirements and check whether tests defend that behavior |
| `reuse` | Find existing mechanisms that new code duplicates |
| `simplification` | Find unnecessary structure, special cases, indirection, and generated-code residue |
| `efficiency` | Inspect costly paths, avoidable work, copying, allocation, I/O, and scaling |
| `conventions` | Cite the applicable written rule, its source, violating code, and required correction |
| `altitude` | Name the local symptom, responsible component, better placement, and concrete cost |
| `reframe` | Name the incidental complexity, the new model, what it deletes, and the behavior it preserves |

A worker may emit several finding dimensions.
Different subjects may expose the same problem.
A convention, altitude, or reframe finding needs concrete evidence, not a style preference.
An altitude or reframe recommendation that contradicts an approved design identifies that decision; it is not permission for an automatic redesign.
Follow `grading.md` § Review procedures for changed behavior, removed behavior, and caller impact.

## Primary rubric map

Subjects are investigation procedures, not restrictions on which findings a worker can report.
Use this map to prepare the initial rubric material without copying the whole repository into every worker prompt.

| Subject | Primary dimensions |
| --- | --- |
| changed-behavior | correctness, telemetry, security |
| removed-behavior | correctness, spec, assertions |
| caller-impact | correctness, encapsulation, compat |
| security | security |
| spec-tests | spec, assertions, tests |
| reuse | nih, deslop, dependencies |
| simplification | complexity, deslop |
| efficiency | efficiency |
| conventions | conventions |
| altitude | altitude, encapsulation, complexity, scope |
| reframe | reframe, complexity, altitude |

Read `dimension-<name>.md` for each primary dimension of your assignment in that first read call.
Read another rubric file before you classify a finding outside the primary set.
A combined assignment can have more than about four primary dimensions.
It then reads each rubric when it has a candidate finding of that dimension, in one batched read.
A review brief without a subject is a combined assignment over every dimension.

## Output and ownership

Emit full finding rows in the finding form of `dimensions.md`.
Add `also-relevant-to: [<dimension>, ...]` where another rubric may apply.
Pass every candidate with a nameable failure scenario or concrete design cost through; the verifier filters.
Do not state that a changed behavior is clean unless you can show the evidence.
If you cannot show that it is safe, and you can name neither a failure scenario nor a concrete design cost, add an `Open questions` list after the finding rows, with one item per question.
Give each item its `path:line` and the missing evidence.
A candidate with a nameable failure scenario or a concrete design cost stays a finding row, with `confidence: speculating` when needed. An open question never replaces it.
An open question is not a finding row. Do not use the finding form for it.
Do not spawn reviewers, deduplicate, or reconcile results or severity.
Do not apply fixes, edit production files, or write the canonical report.
A rubric's pointer to `dimension-boundaries.md` names the table of boundary tiebreakers.
With a router assignment, the coordinator applies that table; do not read it or apply its tiebreakers.
With no coordinator, read it and apply its tiebreakers before you choose between two dimensions for one defect.

## Rules

Do not invent evidence. Cite files, diffs, commands, or unavailable-source notes.
Agree when the diff is fine. An empty dimension is a valid outcome, not a gap to fill.
Keep confidence qualitative (`certain | speculating | don't know`); never use a numeric score.
