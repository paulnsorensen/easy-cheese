# scope

Review whether the diff is one coherent change. Look for two or more change groups with no import or call between them. Look for a mechanical change, such as a rename, a format pass, or a file move. Look for a behavior change mixed into that mechanical change. Look for drive-by edits outside the stated purpose. A mixed change is harder to review, revert, bisect, and backport.

| Base | Trigger |
| --- | --- |
| `high` | Assign `high` when a mechanical change hides a behavior change in the same hunks, or unrelated behavior changes ship together so that one cannot be reverted alone |
| `medium` | Assign `medium` when the diff holds two or more independent change groups that can land and revert separately |
| `low` | Assign `low` to a small drive-by edit outside the stated purpose |

`structural` looks like: A mixed change lands as one commit. Later reverts, bisects, and backports must split it by hand.

Scope has no default `blocker` row. A base `high` finding with `fix-cost-later: structural` still reaches `blocker` after the compounding bump.

Two file groups with no import between them are a candidate, not a finding. A shared purpose, such as one feature across a client and a server, keeps the groups one change. Name each group and the purpose that it serves.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Split `<group>` into its own PR" / "Land the `<mechanical change>` first, then the behavior change" / "Move the drive-by edit to `<file>` into a separate commit".
