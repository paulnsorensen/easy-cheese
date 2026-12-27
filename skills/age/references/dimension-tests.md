# tests

Review whether tests defend the behavior that the diff changes. `assertions` grades the quality of a test that exists. `tests` grades a changed behavior that no test reaches. Look for changed source paths with no matching test change. Look for a bug fix with no regression test. Look for new public behavior with no test. Look for a deleted test with no replacement. Look for a new branch, error path, or boundary case that no test executes.

| Base | Trigger |
| --- | --- |
| `high` | Assign `high` when changed behavior on a published contract, security, or data path has no test that reaches it, or a bug fix on such a path lands without a regression test |
| `medium` | Assign `medium` when a new or changed internal branch, error path, or boundary case has no test and the module has tests to extend, or a test is deleted with no replacement, or a bug fix off those paths lands without a regression test |
| `low` | Assign `low` when a small leaf change has no test and a test costs only a few lines |

`structural` looks like: An untested public behavior becomes the base for new callers. Each caller adds behavior that a later test must pin down at once.

Tests has no default `blocker` row. A base `high` finding with `fix-cost-later: structural` still reaches `blocker` after the compounding bump.

A changed source path without a changed test path is a candidate, not a finding. Read the existing tests first: a test that already reaches the changed behavior closes the gap. Name the untested behavior and the input that a test must use.

Boundaries: `dimension-boundaries.md` owns every ownership rule. Read that table before you assign a dimension.

Recommendation shape: "Add a test that drives `<input>` through `<function>` and asserts `<result>`" / "Add a regression test for `<bug>` before the fix" / "Restore the deleted `<test>` or replace it with `<test>`".
