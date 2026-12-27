# encapsulation

Look for cross-module access to internals, public APIs that leak implementation types, and parameters that carry excess context. Look for new exports without a use case. Check import direction and crust integrity against [`../../cheese/references/sliced-bread.md`](../../cheese/references/sliced-bread.md), and flag a crust delta the spec's Placement block did not name. Also look for a domain invariant lifted from its producer and enforced above it by every caller. Check whether the producer could absorb error, default, or configuration decisions instead of exporting them.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` when a public API leaks an ORM model, infra adapter, framework type, or storage internal across the slice boundary. Also assign it when a slice's `index` re-exports an internal type. |
| `high` | Assign `high` when code reaches another slice's internals and bypasses crust/index |
| `high` | Assign `high` when callers must invoke or repeat a guard/validation outside the producer. The domain then fails to enforce its invariant, so callers can skip it. Also assign `high` when a symbol is public solely for calls from above the domain layer. |
| `high` | Assign `high` when every caller must handle an error, empty/boundary case, or configuration decision identically. Use this tier when the producer has the information to absorb that decision, such as returning an empty result instead of raising or applying a safe default instead of demanding one. |
| `medium` | Assign `medium` to a module-internal leak that exposes private detail across files inside one slice |
| `low` | Assign `low` when one class touches another class's private member within the same file |

`structural` looks like: A slice `index` re-exports a leaked internal type. Downstream slices build on it.

Look for a guard inside a slice that only external entry points call. Look for N callers that repeat one check before or after one producer. Look for a public/exported guard whose only consumers sit above the domain layer. Look for callers that apply a check inconsistently. A false-clean result often hides this violation: a private helper becomes public and crust-exported. A diff-scoped pass can grade this clean. Treat the violation as inherited when the diff does not introduce it.

Look for N callers that wrap the same call in the same `try`/`except`. Look for the same literal at the same parameter at every call site. Look for callers that re-derive the same default. Test whether the producer has the information to decide. Treat a parameter as valid when callers legitimately differ. Treat a configuration parameter as a finding when no caller can set it correctly.
The module should compute that value itself. Do not flag a knob that expresses genuine caller-specific policy.

Use deslop for duplication caused by a misplaced invariant. Use complexity for a boundary-leaking parameter. Read the full rules in `dimension-boundaries.md`.

Here, the base tier is also the location tier. The contract bump can raise an already-blocker finding, but the cap stops it.

Use one of these recommendation shapes:

- "Import from `<slice>/index` instead of `<slice>/internal/foo`"
- "Narrow the public surface to `<minimal-type>`"
- "Move the `<invariant>` into `<producer>` so every caller inherits it; drop the external guard and narrow the public surface"
- "Return an empty `<result>` instead of raising on the boundary case"
- "Absorb `<default>` into `<producer>` and drop the parameter"
- "Compute `<constant>` inside the module instead of asking every caller for it"
