# conventions

Review explicit repository, language, and wrapper conventions rather than personal taste. A `conventions` finding is valid only when it names the exact applicable rule, its source, the offending code, and a concrete correction. Use this evidence contract in the finding claim: `rule: <exact rule or identifier>; source: <path:line>; code: <path:line>; correction: <action>`. If any part is missing, state the uncertainty in the review text instead of emitting a finding.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` only when an explicit convention violation leaves a security, data, or release-control exposure open |
| `high` | Assign `high` when an explicit safety, compatibility, or published wrapper convention is violated at a boundary and the correction prevents incident or rework |
| `medium` | Assign `medium` when an explicit project or language convention is violated and the correction is required for maintainability or predictable tooling |
| `low` | Assign `low` when a documented non-safety convention is missed and the concrete correction is local |

Do not infer a convention from aesthetics, an unapproved preference, or an architecture concern. Do not infer who or what wrote the code. Keep architecture placement in `altitude` and runtime risk in `correctness`, `security`, or `telemetry`. Read the applicable instruction source and the enclosing code before grading clean.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Apply `<exact-rule>` from `<source>` to `<code>`" / "Use `<project-convention>` at `<boundary>`" / "Confirm the documented exception for `<code>`".
