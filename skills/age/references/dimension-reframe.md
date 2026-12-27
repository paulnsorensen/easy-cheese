# reframe

Review whether a different model of the change deletes complexity instead of moving it. Altitude asks where behavior belongs. Reframe asks whether the behavior, branch, or concept needs to exist. A valid `reframe` finding must name all four: `incidental complexity`, `new model`, `deleted`, and `behavior preserved`.

- `incidental complexity`: the branches, modes, flags, helpers, or layers that the change adds or keeps only because of its current model.
- `new model`: the different state model, ownership, default flow, or existing abstraction that the change can use instead.
- `deleted`: the named branches, concepts, or layers that disappear under the new model. Count them.
- `behavior preserved`: the observable behavior that stays the same, and the tests or callers that prove it.

A change that moves the same concepts to a different place is not a reframe finding. Use `altitude` or `complexity` for it. A preference for a different style is not a finding.

Look for one-off booleans, nullable modes, or flags that split an existing flow. Look for repeated conditionals that signal a missing model. Look for special-case logic that a better default removes. Look for a new layer that an existing abstraction already covers. Look for a refactor that moves complexity but does not reduce the number of concepts a reader must hold.

| Base | Trigger |
| --- | --- |
| `high` | Assign `high` when the diff adds a mode, flag, or branch family to a shared flow, and a visible new model deletes it and the branches it already forces |
| `medium` | Assign `medium` when a new model deletes a layer, a helper set, or two or more branches that the diff adds or extends |
| `low` | Assign `low` when a local new model deletes one branch or helper with no change outside the function |

`structural` looks like: New features keep landing as special cases on the incidental model. Each one adds a branch that the reframe must later delete.

Reframe has no default `blocker` row. A base `high` finding with `fix-cost-later: structural` still reaches `blocker` after the compounding bump.

When an approved design intentionally chooses the current model, treat a reframe finding as an explicit decision for the user to confirm or reject. Do not turn a reframe finding into an automatic `/cure` rewrite; the recommendation must preserve the approved decision or explicitly request that it be changed. A reframe is often `fix-cost-now: sprawling`, so the handoff asks before `/cure` applies it.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Reframe `<model>` as `<new model>` so `<branches>` disappear" / "Make `<default>` the only flow and delete `<special cases>`" / "Extend `<existing abstraction>` and delete `<new layer>`".
