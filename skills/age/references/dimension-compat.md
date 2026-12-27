# compat

Review whether the change breaks consumers of a published surface. A published surface is something that callers outside the diff can use. It can be an exported symbol, a CLI flag or command, a configuration key, a wire or file format, a schema, or an enum value. Look for a removed or renamed export. Look for a changed signature, return shape, or default. Look for a removed enum value, field, or CLI flag. Check for a version bump, a migration, a deprecation path, and updated callers.

| Base | Trigger |
| --- | --- |
| `blocker` | Assign `blocker` when a released library API or a wire protocol breaks existing consumers and no major version bump, migration, or compatibility path exists. Also assign `blocker` when a stored data format breaks and no migration or documented recovery path exists, even with a major version bump |
| `high` | Assign `high` when the diff removes, renames, or reshapes an export, CLI surface, or configuration key that known callers use, and the diff does not update those callers |
| `medium` | Assign `medium` when a versioned break leaves documentation, examples, or the changelog stale, or a changed default silently changes behavior for existing callers |
| `low` | Assign `low` when the diff removes or renames an export with no known consumer and records no note of the change |

`structural` looks like: Consumers adapt to a break that has no version or migration path. Each consumer that adapts makes a revert a second break.

A removed export is a candidate, not a finding. Search for callers inside and outside the repository first, and read the version and release notes. Name the broken consumer or the published surface that consumers can use.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Keep `<old-name>` as a deprecated alias until `<version>`" / "Bump the major version and record the break in `<changelog>`" / "Update `<caller>` to the new `<signature>` in this change".
