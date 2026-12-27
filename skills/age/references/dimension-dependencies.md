# dependencies

Review dependency changes in manifests, lockfiles, and imports. Look for a manifest change without its lockfile, and a lockfile change without its manifest. Look for an import of a package that no manifest declares. Look for a new third-party package for a task that the standard library or an existing dependency already does. Look for a version range that is wider than the project's pin style. Look for a dependency that stays declared after its last import leaves.

| Base | Trigger |
| --- | --- |
| `high` | Assign `high` when the manifest and the lockfile disagree, or runtime code imports a package that no manifest declares |
| `medium` | Assign `medium` when a new third-party package does a task that the standard library or an existing dependency already does, or a runtime version range is wider than the project's pin style |
| `low` | Assign `low` when a development-only dependency misses the pin style, or a declared dependency has no remaining import |

`structural` looks like: Other modules import a new dependency. Removing or replacing it later requires migrating every import.

Dependencies has no default `blocker` row. A base `high` finding with `fix-cost-later: structural` still reaches `blocker` after the compounding bump.

Read the manifest, the lockfile, and the import sites together before grading. A new import that a manifest already declares is not a finding. A lockfile-only change that the manifest ranges still satisfy is not a finding.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Regenerate `<lockfile>` with `<command>`" / "Declare `<package>` in `<manifest>`" / "Use `<stdlib-or-existing-dependency>` instead of adding `<package>`" / "Remove `<package>` from `<manifest>`".
