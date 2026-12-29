# Grading

Each dimension answers **what kind of problem**. Severity answers **how bad this one is**. The two remain orthogonal.
Each dimension's rubric is `dimension-<name>.md` in this directory. Read it before you grade a finding of that dimension.
`dimension-boundaries.md` owns the primary-dimension tiebreakers.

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

Severity is computed, not declared.
It starts at the base tier. Each bump then applies in the order below.
Both bumps can apply to one finding. The result is capped at `blocker`.

1. **Base** — Use the base-severity table of the dimension's rubric. When more than one row of a rubric matches, the highest matching row wins.
2. **Location bump** — Add one tier when `location = contract` and the dimension is location-sensitive (see § Location sensitivity).
3. **Compounding bump** — Add one tier when `fix-cost-later = structural`.

A class-private encapsulation leak lands at `low`. The same leak at a slice's `index` re-export lands at `blocker` (base `high` → contract bump → structural fix-cost bump, capped).

## Location classification

| Tier | Definition |
| --- | --- |
| `class` | The scope stays inside one class / type / file's private scope. The caller graph stays inside the file. |
| `module` | The scope stays within one module / slice. Calls cross files but stay inside the slice's internal namespace. |
| `cross-module` | The caller reaches another module's internals and bypasses the public index/crust. |
| `contract` | The caller crosses an ingress/egress boundary, such as a public slice `index`, HTTP/RPC handler signature, DB schema, language-FFI boundary, plugin extension point, or published library API. |

In projects without an explicit public-index layer, classify a direct import of another file's internal function across a package boundary as `cross-module`. This includes flat scripts and packages without an `__init__` re-export surface. Classify CLI `argv` / stdin ingress as `contract`.

## Location sensitivity

The `contract` bump applies only to dimensions where boundary position changes finding impact:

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

Count the distinct files in the proposed fix's blast radius, and the distinct modules that hold them.
Use each logical package root to count modules. For example, `src/app/billing` and `src/app/auth` count as two modules. Do not count the shared `src/app` parent.
Do not bucket the counts mentally. A command or the program that reads the finding sorts them into `contained`, `moderate`, or `sprawling`.

Do not bump severity with fix-cost-now. It explains effort and supports triage scheduling.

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

A deterministic fact or an ast-grep hit can support a finding in any dimension. A hit is evidence to confirm or reject, never a finding by itself. Read the cited code before you emit the finding. When no static evidence is available, review every dimension from the diff and the source. Do not report the gap as a finding.

## Review procedures

### Changed behavior

For every changed behavior, inspect the enclosing function or method and one caller and callee before grading it clean. Check the language/runtime pitfalls that apply to the file, including evaluation order, nullability, ownership or borrowing, async cancellation, exception propagation, and coercion. Follow wrapper, proxy, adapter, and generated-code paths to the real boundary; a wrapper that drops a guard, changes a return shape, or swallows an exception is part of the changed behavior. Preserve telemetry review: a caught failure still needs the project's structured log, metric, or trace unless the path is intentionally interactive.

The same pattern in other code is not evidence that the changed code is safe. Grade the changed code on its own failure scenario. An older site with the same defect is a second instance of the defect, not a precedent.

### Removed behavior and dropped invariants

For every line the diff deletes or replaces, name the behavior or invariant it enforced, then search the replacement code and its callers for where that invariant is re-established. Treat removed guards, validations, error paths, cleanup, tests covering a real case, and telemetry as candidates until the replacement provides equivalent protection. A missing re-establishment is a finding in the dimension that owns the lost protection, or in `correctness` when no other dimension owns it; a named requirement that is no longer met also receives a `spec` finding.

### Caller impact

For each changed function, method, exported type, or wrapper, find its callers and callees. Check every affected consumer for new preconditions, changed return shapes, new exceptions, ordering or timing dependencies, and unsafe parallel changes in the same diff. Include non-test callers and indirect callers through proxies or adapters; an empty caller search is evidence to record, not permission to assume the change is unconnected.
