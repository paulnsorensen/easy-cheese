# altitude

Review whether behavior sits at the right abstraction level and has the right owner. A valid `altitude` finding must name all four: `symptom`, `owner`, `better placement`, and `concrete cost`. Examples include a policy-free wrapper that adds a layer, a decision owned by every caller instead of its producer, or a module boundary that leaves callers responsible for internals. Architecture preference alone is not a finding.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` only when the misplaced boundary creates an open security, data, or irreversible side-effect exposure; emit the underlying `security` or `correctness` finding too |
| `high` | Assign `high` when a misplaced owner or abstraction boundary forces multiple consumers to duplicate policy or depend on internals, creating material rework |
| `medium` | Assign `medium` when a wrapper, split, or owner mismatch adds a measurable layer or repeats a decision across callers |
| `low` | Assign `low` when a local placement mismatch has a named owner, better placement, and one concrete contained cost |

When an approved design intentionally chooses the current placement, treat a contrary observation as an explicit decision for the user to confirm or reject. Do not turn an altitude preference into an automatic `/cure` rewrite; the recommendation must preserve the approved decision or explicitly request that it be changed.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Move `<behavior>` to `<owner>` after confirming the approved placement" / "Inline `<wrapper>` beside `<caller>` and record the placement decision" / "Keep `<boundary>` and record why its concrete cost is accepted".
