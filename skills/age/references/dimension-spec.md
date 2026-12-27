# spec

Look for behavior in the spec but not in the diff.
Look for behavior in the diff but not in the spec.
Look for renamed concepts, relocated boundaries, and missing acceptance criteria.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` to silent drift on a security, data, or correctness requirement that the spec explicitly fixes |
| `high` | Assign `high` when behavior contradicts the spec |
| `medium` | Assign `medium` when the implementation partially meets an acceptance criterion |
| `low` | Assign `low` to naming or style drift that the user can realign in 30s |

`structural` looks like: A dropped requirement becomes baked into downstream behavior. Later code depends on it.

The diff can inherit a requirement that an earlier commit dropped without restoring or violating it. Compare the diff against the spec.

Locate the spec before grading. Search the durable spec corpus with `python3 skills/age/scripts/age.pyz artifact-path specs <slug>`. If the resolver is unavailable, use the legacy literal `.cheese/specs/<slug>.md`. See `../../cheese/references/formatting.md` § Corpus location. Never hardcode `.cheese/specs/`. Then search unresolved items in `.cheese/press/<slug>.md`. Next, search the PR body or linked issue with `gh pr view`. Finally, search a commit-message ticket ref. If no source resolves, record "no spec located; searched [list]". Grade spec findings `don't know` rather than clean when no source resolves.

Use correctness for contract commitments to spec and runtime risk to correctness. Emit both. Read the full rules in `dimension-boundaries.md`.

Recommendation shape: "Restore the X requirement" / "Confirm with the user that Y is intentional" / "Update the spec to reflect Z".
