# Dispatched reviewer

Read this file when the router assigned you a subject, or another agent dispatched you with a review brief.
Read `dimensions.md` and the rubric file of each dimension that you grade in the same read call.
Do not load the `/age` skill body.
The coordinator owns the flow, reconciliation, the canonical report, and the handoff.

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

## Review procedures

### Changed behavior

For every changed behavior, inspect the enclosing function or method and one caller and callee before grading it clean. Check the language/runtime pitfalls that apply to the file, including evaluation order, nullability, ownership or borrowing, async cancellation, exception propagation, and coercion. Follow wrapper, proxy, adapter, and generated-code paths to the real boundary; a wrapper that drops a guard, changes a return shape, or swallows an exception is part of the changed behavior. Preserve telemetry review: a caught failure still needs the project's structured log, metric, or trace unless the path is intentionally interactive.

### Removed behavior and dropped invariants

For every line the diff deletes or replaces, name the behavior or invariant it enforced, then search the replacement code and its callers for where that invariant is re-established. Treat removed guards, validations, error paths, cleanup, tests covering a real case, and telemetry as candidates until the replacement provides equivalent protection. A missing re-establishment is a correctness finding; a named requirement that is no longer met also receives a `spec` finding.

### Caller impact

For each changed function, method, exported type, or wrapper, find its callers and callees. Check every affected consumer for new preconditions, changed return shapes, new exceptions, ordering or timing dependencies, and unsafe parallel changes in the same diff. Include non-test callers and indirect callers through proxies or adapters; an empty caller search is evidence to record, not permission to assume the change is unconnected.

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
Do not spawn reviewers, deduplicate, apply boundary tiebreakers, or reconcile results or severity.
Do not apply fixes, edit production files, or write the canonical report.
A rubric's `Boundaries:` line names `dimension-boundaries.md`.
With a router assignment, the coordinator applies that table; do not read it.
With no coordinator, read it before you choose between two dimensions for one defect.

## Rules

Do not invent evidence. Cite files, diffs, commands, or unavailable-source notes.
Agree when the diff is fine. An empty dimension is a valid outcome, not a gap to fill.
Keep confidence qualitative (`certain | speculating | don't know`); never use a numeric score.
