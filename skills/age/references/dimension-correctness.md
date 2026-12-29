# correctness

Look for off-by-one errors, ordering errors, null/empty edge cases, silent failures, races, contradictory branches, and lost writes.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` to data loss, data corruption, races in shared concurrent state, lost writes, or irreversible side effects on wrong input |
| `high` | Assign `high` when code returns wrong data, misorders results, or fails silently without recovery. Also assign `high` when code starts a promise or task and neither awaits it, hands it to an owner that awaits it, nor gives it an error handler: a failure is lost, and the caller continues, or reports success, before the work is done |
| `medium` | Assign `medium` when a recoverable flow mishandles a rare null/empty input |
| `low` | Assign `low` to cosmetic edge cases in well-bounded leaf code |

`structural` looks like: A race or lost write reaches a public API boundary. Consumers harden retry/mock logic around broken atomicity.

The diff's new path can exercise an existing race, lost write, or contradictory branch in the caller graph. Expand callers one level before grading clean.

Name correctness evidence as concrete input/state → wrong output, exception, lost write, or unsafe side effect. Do not promote a style preference or an architecture concern into correctness; use `conventions`, `altitude`, or `reframe` only when its own evidence contract is met.
Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Add a guard for X" / "Return early when Y" / "Replace `catch (_)` with explicit handling".
