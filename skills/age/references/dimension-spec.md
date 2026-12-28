# spec

Look for behavior in the spec but not in the diff.
Look for behavior in the diff but not in the spec.
Look for renamed concepts, relocated boundaries, and missing acceptance criteria.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` to silent drift on a security, data, or correctness requirement that the spec explicitly fixes |
| `high` | Assign `high` when behavior contradicts the spec |
| `medium` | Assign `medium` when the implementation partially meets an acceptance criterion |
| `low` | Assign `low` to naming or style drift that a person can realign in 30s |

`structural` looks like: A dropped requirement becomes baked into downstream behavior. Later code depends on it.

The diff can inherit a requirement that an earlier commit dropped without restoring or violating it. Compare the diff against the spec.

Locate the spec before grading. Search the places where the project keeps specs, the pull request text, and the linked issue. If no source resolves, record "no spec located; searched [list]", emit no `spec` finding, and do not report `spec` as clean.

Use spec for the broken contract commitment. Emit a second finding for the runtime risk in the dimension that owns it, or in correctness when no other dimension owns it. Read the full rules in `dimension-boundaries.md`.

Recommendation shape: "Restore the X requirement" / "Confirm with the author that Y is intentional" / "Update the spec to reflect Z".
