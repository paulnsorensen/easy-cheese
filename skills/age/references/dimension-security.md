# security

Look for authN/authZ holes, injection, secrets in source/logs/URLs, tainted inputs reaching dangerous sinks, and crypto missteps.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` to injection (SQL/shell/template/deser), authn bypass, secrets in source, RCE, or plaintext secrets on the wire |
| `high` | Assign `high` when unvalidated input reaches a dangerous sink, internal-route authz breaks, or weak crypto protects durable data |
| `medium` | Assign `medium` when tainted input reaches a limited surface with secondary validation, or an auth-adjacent route lacks a rate limit |
| `low` | Assign `low` when already-validated input lacks defense in depth |

`structural` looks like: A taint path crosses a published signature. Every consumer must validate again after the contract leaks the unsafe shape.

The diff can add a caller to an existing tainted-input path or missing authz. Trace the input to its boundary before grading clean.

Define a *dangerous sink* as any call that executes, queries, renders, deserializes, or persists its argument. Examples include SQL/shell exec, template render, `eval` / `pickle` / `yaml.load`, file-path open, and requests to an internal service. Define *secondary validation* as an independent check downstream of the sink's entry that constrains the value. Examples include a schema parse, an allowlist, and a parameterized query. These checks prevent unconstrained tainted values from reaching the sink.

Use telemetry for secrets-in-logs. Use security for access-control findings. Use nih for reinvented crypto or sanitizers. Read the full rules in `dimension-boundaries.md`.

Recommendation shape: "Validate at the boundary" / "Use the project's existing `<helper>`" / "Move secret to env or vault".
